import hashlib
import json
from pathlib import Path
from typing import ClassVar

import boto3
import httpx
import pytest
import respx
from moto import mock_aws

from tuneflow_runner.interfaces import RunContext, RunnerError
from tuneflow_runner.jobspec import JobSpec, Output
from tuneflow_runner.uploaders import gdrive as gdrive_mod
from tuneflow_runner.uploaders import get_uploader
from tuneflow_runner.uploaders import hf_hub as hf_mod

FIXTURES = Path(__file__).parent / "fixtures" / "export"
RUN_ID = "run_export_test"


class NullReporter:
    def __init__(self):
        self.logs = []

    def status(self, status, message=""): ...

    def log(self, line, level="info"):
        self.logs.append(line)

    def metric(self, step, **values): ...

    def artifact(self, kind, uri, size_bytes=None, meta=None): ...

    def failure(self, code, detail): ...


@pytest.fixture
def ctx(tmp_path):
    spec = JobSpec.model_validate_json((FIXTURES / "spec.json").read_text())
    return RunContext(spec=spec, workdir=tmp_path, reporter=NullReporter())


@pytest.fixture
def files(tmp_path):
    model = tmp_path / "merged"
    (model / "sub").mkdir(parents=True)
    (model / "config.json").write_text('{"a": 1}')
    (model / "sub" / "w.bin").write_bytes(b"weights")
    gguf = tmp_path / "model-q4_k_m.gguf"
    gguf.write_bytes(b"GGUF" * 100)
    return [model, gguf]


def out(**data) -> Output:
    return Output.model_validate(data)


# --- local -------------------------------------------------------------------------------


def test_local_copies_under_run_id(ctx, files, tmp_path):
    dest = tmp_path / "dest"
    uploader = get_uploader("local")
    uris = uploader.upload(ctx, out(type="local", path=str(dest)), files)
    assert (dest / RUN_ID / "merged" / "sub" / "w.bin").read_bytes() == b"weights"
    assert (dest / RUN_ID / "model-q4_k_m.gguf").exists()
    assert uris == [str(dest / RUN_ID / "merged"), str(dest / RUN_ID / "model-q4_k_m.gguf")]


# --- hf_hub ------------------------------------------------------------------------------


class FakeHfApi:
    instances: ClassVar[list] = []

    def __init__(self, token=None, **kwargs):
        self.token = token
        self.calls = []
        FakeHfApi.instances.append(self)

    def create_repo(self, repo_id, **kwargs):
        self.calls.append(("create_repo", repo_id, kwargs))

    def upload_folder(self, **kwargs):
        self.calls.append(("upload_folder", kwargs))

    def upload_file(self, **kwargs):
        self.calls.append(("upload_file", kwargs))


def test_hf_creates_private_repo_and_uploads(ctx, files, monkeypatch):
    FakeHfApi.instances = []
    monkeypatch.setattr(hf_mod, "HfApi", FakeHfApi)
    monkeypatch.setenv("TF_HF_TOKEN", "hf_secret_value")
    output = out(
        type="hf_hub", repo_id="my-team/support-bot", private=True, token_env="TF_HF_TOKEN"
    )

    uris = get_uploader("hf_hub").upload(ctx, output, files)

    [api] = FakeHfApi.instances
    assert api.token == "hf_secret_value"
    assert api.calls[0] == (
        "create_repo",
        "my-team/support-bot",
        {"private": True, "exist_ok": True},
    )
    kinds = [c[0] for c in api.calls[1:]]
    assert kinds == ["upload_folder", "upload_file"]
    folder = api.calls[1][1]
    assert folder["repo_id"] == "my-team/support-bot" and folder["folder_path"] == str(files[0])
    single = api.calls[2][1]
    assert single["path_in_repo"] == "model-q4_k_m.gguf"
    assert uris == ["https://huggingface.co/my-team/support-bot"] * 2


def test_hf_missing_token_env_is_upload_failed(ctx, files, monkeypatch):
    monkeypatch.setattr(hf_mod, "HfApi", FakeHfApi)
    monkeypatch.delenv("TF_HF_TOKEN", raising=False)
    output = out(type="hf_hub", repo_id="a/b", token_env="TF_HF_TOKEN")
    with pytest.raises(RunnerError) as exc:
        get_uploader("hf_hub").upload(ctx, output, files)
    assert exc.value.code == "upload_failed"
    assert "TF_HF_TOKEN" in exc.value.detail


# --- gdrive ------------------------------------------------------------------------------

DRIVE = "https://www.googleapis.com/drive/v3/files"
UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"


class FakeDrive:
    """A tiny in-memory Drive v3: folder creation + resumable uploads."""

    def __init__(self, corrupt=False):
        self.folders = []  # (name, parent, id)
        self.files = {}  # id -> {"name", "parent", "data"}
        self.sessions = {}
        self.corrupt = corrupt
        self.auth = set()
        self._n = 0

    def _id(self, prefix):
        self._n += 1
        return f"{prefix}{self._n}"

    def create(self, request):
        self.auth.add(request.headers.get("authorization"))
        body = json.loads(request.content)
        assert body["mimeType"] == "application/vnd.google-apps.folder"
        fid = self._id("fold")
        self.folders.append((body["name"], body["parents"][0], fid))
        return httpx.Response(200, json={"id": fid})

    def start(self, request):
        self.auth.add(request.headers.get("authorization"))
        assert request.url.params["uploadType"] == "resumable"
        body = json.loads(request.content)
        sid = self._id("sess")
        self.sessions[sid] = {
            "name": body["name"],
            "parent": body["parents"][0],
            "data": b"",
            "total": int(request.headers["x-upload-content-length"]),
        }
        return httpx.Response(
            200, headers={"Location": f"{UPLOAD}?uploadType=resumable&upload_id={sid}"}
        )

    def put(self, request):
        sid = request.url.params["upload_id"]
        sess = self.sessions[sid]
        sess["data"] += request.content
        if len(sess["data"]) < sess["total"]:
            return httpx.Response(308, headers={"Range": f"bytes=0-{len(sess['data']) - 1}"})
        fid = self._id("file")
        data = sess["data"] + (b"!" if self.corrupt else b"")
        self.files[fid] = {"name": sess["name"], "parent": sess["parent"], "data": sess["data"]}
        return httpx.Response(200, json={"id": fid, "md5Checksum": hashlib.md5(data).hexdigest()})

    def mount(self, router):
        router.post(DRIVE).mock(side_effect=self.create)
        router.post(UPLOAD).mock(side_effect=self.start)
        router.put(url__startswith=UPLOAD).mock(side_effect=self.put)


@pytest.fixture
def small_chunks(monkeypatch):
    monkeypatch.setattr(gdrive_mod, "CHUNK_SIZE", 64)


def test_gdrive_creates_run_folder_and_verifies_md5(ctx, files, monkeypatch, small_chunks):
    monkeypatch.setenv("TF_GDRIVE_TOKEN", "ya29.secret")
    drive = FakeDrive()
    with respx.mock(assert_all_called=False) as router:
        drive.mount(router)
        uris = get_uploader("gdrive").upload(
            ctx, out(type="gdrive", folder_id="PARENT", token_env="TF_GDRIVE_TOKEN"), files
        )

    run_folder = next(f for f in drive.folders if f[0] == RUN_ID)
    assert run_folder[1] == "PARENT"
    assert drive.auth == {"Bearer ya29.secret"}
    names = {f["name"]: f for f in drive.files.values()}
    assert names["model-q4_k_m.gguf"]["data"] == b"GGUF" * 100  # 400 bytes in 64-byte chunks
    assert names["model-q4_k_m.gguf"]["parent"] == run_folder[2]
    merged_folder = next(f for f in drive.folders if f[0] == "merged")
    assert merged_folder[1] == run_folder[2]
    assert names["config.json"]["parent"] == merged_folder[2]
    assert names["w.bin"]["data"] == b"weights"
    assert uris == [f"https://drive.google.com/drive/folders/{run_folder[2]}"] * 2


def test_gdrive_md5_mismatch_is_upload_failed(ctx, files, monkeypatch, small_chunks):
    monkeypatch.setenv("TF_GDRIVE_TOKEN", "ya29.secret")
    with respx.mock(assert_all_called=False) as router:
        FakeDrive(corrupt=True).mount(router)
        with pytest.raises(RunnerError) as exc:
            get_uploader("gdrive").upload(
                ctx, out(type="gdrive", folder_id="PARENT", token_env="TF_GDRIVE_TOKEN"), files
            )
    assert exc.value.code == "upload_failed"
    assert "md5" in exc.value.detail.lower()
    assert "ya29.secret" not in exc.value.detail


def test_gdrive_http_error_is_upload_failed(ctx, files, monkeypatch):
    monkeypatch.setenv("TF_GDRIVE_TOKEN", "ya29.secret")
    with respx.mock(assert_all_called=False) as router:
        router.post(DRIVE).mock(
            return_value=httpx.Response(403, json={"error": {"message": "nope"}})
        )
        with pytest.raises(RunnerError) as exc:
            get_uploader("gdrive").upload(
                ctx, out(type="gdrive", folder_id="PARENT", token_env="TF_GDRIVE_TOKEN"), files
            )
    assert exc.value.code == "upload_failed"
    assert "403" in exc.value.detail


# --- s3 ----------------------------------------------------------------------------------


def test_s3_uploads_under_run_prefix(ctx, files, monkeypatch):
    monkeypatch.setenv("TF_S3_KEY", "AKIDEXAMPLE")
    monkeypatch.setenv("TF_S3_SECRET", "s3-secret")
    with mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="models")
        output = out(
            type="s3",
            bucket="models",
            prefix="team/",
            region="us-east-1",
            access_key_env="TF_S3_KEY",
            secret_key_env="TF_S3_SECRET",
        )
        uris = get_uploader("s3").upload(ctx, output, files)
        keys = sorted(o["Key"] for o in s3.list_objects_v2(Bucket="models")["Contents"])
        body = s3.get_object(Bucket="models", Key=f"team/{RUN_ID}/merged/sub/w.bin")["Body"].read()

    assert keys == [
        f"team/{RUN_ID}/merged/config.json",
        f"team/{RUN_ID}/merged/sub/w.bin",
        f"team/{RUN_ID}/model-q4_k_m.gguf",
    ]
    assert body == b"weights"
    assert uris == [
        f"s3://models/team/{RUN_ID}/merged/",
        f"s3://models/team/{RUN_ID}/model-q4_k_m.gguf",
    ]


def test_s3_without_prefix(ctx, files, monkeypatch):
    monkeypatch.setenv("TF_S3_KEY", "AKIDEXAMPLE")
    monkeypatch.setenv("TF_S3_SECRET", "s3-secret")
    with mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="models")
        output = out(
            type="s3", bucket="models", access_key_env="TF_S3_KEY", secret_key_env="TF_S3_SECRET"
        )
        get_uploader("s3").upload(ctx, output, files[1:])
        keys = [o["Key"] for o in s3.list_objects_v2(Bucket="models")["Contents"]]
    assert keys == [f"{RUN_ID}/model-q4_k_m.gguf"]


def test_unknown_uploader_type():
    with pytest.raises(RunnerError) as exc:
        get_uploader("ftp")
    assert exc.value.code == "unsupported_config"


def test_gdrive_error_body_is_redacted_before_it_is_cut(ctx, files, monkeypatch, no_secret_part):
    token = "ya29." + "DRIVESECRET" * 4
    monkeypatch.setenv("TF_GDRIVE_TOKEN", token)
    body = "e" * 290 + token  # the 300-char cut falls inside the token
    with respx.mock(assert_all_called=False) as router:
        router.post(DRIVE).mock(return_value=httpx.Response(401, text=body))
        with pytest.raises(RunnerError) as exc:
            get_uploader("gdrive").upload(
                ctx, out(type="gdrive", folder_id="PARENT", token_env="TF_GDRIVE_TOKEN"), files
            )
    assert "401" in exc.value.detail
    no_secret_part(token, exc.value.detail)


def _adapter(tmp_path):
    adapter = tmp_path / "adapter"
    adapter.mkdir()
    (adapter / "adapter_config.json").write_text("{}")
    return adapter


def test_hf_puts_the_adapter_in_a_subfolder_next_to_a_merged_model(
    ctx, files, monkeypatch, tmp_path
):
    """Both at the root would make from_pretrained load base+adapter, not the merged weights."""
    FakeHfApi.instances = []
    monkeypatch.setattr(hf_mod, "HfApi", FakeHfApi)
    monkeypatch.setenv("TF_HF_TOKEN", "hf_secret_value")
    merged = files[0]
    ctx.merged_dir, ctx.adapter_dir = merged, _adapter(tmp_path)

    get_uploader("hf_hub").upload(
        ctx, out(type="hf_hub", repo_id="a/b", token_env="TF_HF_TOKEN"), [merged, ctx.adapter_dir]
    )

    [api] = FakeHfApi.instances
    folders = {c[1]["folder_path"]: c[1].get("path_in_repo") for c in api.calls[1:]}
    assert folders[str(merged)] in (None, "", ".")
    assert folders[str(ctx.adapter_dir)] == "adapter"


def test_hf_adapter_only_run_keeps_the_adapter_at_the_root(ctx, monkeypatch, tmp_path):
    FakeHfApi.instances = []
    monkeypatch.setattr(hf_mod, "HfApi", FakeHfApi)
    monkeypatch.setenv("TF_HF_TOKEN", "hf_secret_value")
    ctx.merged_dir, ctx.adapter_dir = None, _adapter(tmp_path)

    get_uploader("hf_hub").upload(
        ctx, out(type="hf_hub", repo_id="a/b", token_env="TF_HF_TOKEN"), [ctx.adapter_dir]
    )

    [api] = FakeHfApi.instances
    assert api.calls[1][1].get("path_in_repo") in (None, "", ".")


class ScriptedSession:
    """A Drive upload session that honours Content-Range, with injected faults."""

    def __init__(self, faults=None, stall=False):
        self.data = b""
        self.total = None
        self.faults = list(faults or [])  # per PUT: None (behave) or an exception/Response
        self.stall = stall
        self.puts = []  # Content-Range headers, in order

    def handler(self, request):
        rng = request.headers["content-range"]
        self.puts.append(rng)
        fault = self.faults.pop(0) if self.faults else None
        if isinstance(fault, Exception):
            raise fault
        if isinstance(fault, httpx.Response):
            return fault
        spec, total = rng.removeprefix("bytes ").split("/")
        self.total = int(total)
        if spec != "*" and not self.stall:
            start = int(spec.split("-")[0])
            self.data = self.data[:start] + request.content
        if len(self.data) >= self.total:
            return httpx.Response(
                200, json={"id": "f1", "md5Checksum": hashlib.md5(self.data).hexdigest()}
            )
        headers = {"Range": f"bytes=0-{len(self.data) - 1}"} if self.data else {}
        return httpx.Response(308, headers=headers)


def _gdrive_one_file(ctx, tmp_path, session, monkeypatch):
    monkeypatch.setenv("TF_GDRIVE_TOKEN", "ya29.secret")
    monkeypatch.setattr(gdrive_mod.time, "sleep", lambda s: None)
    path = tmp_path / "model.gguf"
    path.write_bytes(bytes(range(200)))
    with respx.mock(assert_all_called=False) as router:
        router.post(DRIVE).mock(return_value=httpx.Response(200, json={"id": "RUN"}))
        router.post(UPLOAD).mock(
            return_value=httpx.Response(200, headers={"Location": f"{UPLOAD}?upload_id=s1"})
        )
        router.put(url__startswith=UPLOAD).mock(side_effect=session.handler)
        get_uploader("gdrive").upload(
            ctx, out(type="gdrive", folder_id="PARENT", token_env="TF_GDRIVE_TOKEN"), [path]
        )
    return path


def test_gdrive_upload_that_never_advances_fails(ctx, tmp_path, monkeypatch, small_chunks):
    session = ScriptedSession(stall=True)
    with pytest.raises(RunnerError) as exc:
        _gdrive_one_file(ctx, tmp_path, session, monkeypatch)
    assert exc.value.code == "upload_failed"
    assert "no progress" in exc.value.detail
    assert len(session.puts) <= gdrive_mod.MAX_STALLED_ROUNDS + 2


def test_gdrive_resume_retries_the_status_check(ctx, tmp_path, monkeypatch, small_chunks):
    boom = httpx.ConnectError("reset")
    # chunk 1 ok; chunk 2 drops; first status check drops too; second one answers.
    session = ScriptedSession(faults=[None, boom, boom])
    path = _gdrive_one_file(ctx, tmp_path, session, monkeypatch)
    assert session.data == path.read_bytes()
    # Never restarted from byte 0 after the first chunk.
    assert [p for p in session.puts[1:] if p.startswith("bytes 0-")] == []


def test_gdrive_resume_gives_up_when_status_check_keeps_failing(
    ctx, tmp_path, monkeypatch, small_chunks
):
    boom = httpx.ConnectError("reset")
    session = ScriptedSession(faults=[None] + [boom] * 50)
    with pytest.raises(RunnerError) as exc:
        _gdrive_one_file(ctx, tmp_path, session, monkeypatch)
    assert exc.value.code == "upload_failed"
    assert [p for p in session.puts[1:] if p.startswith("bytes 0-")] == []
    assert len(session.puts) < 20
