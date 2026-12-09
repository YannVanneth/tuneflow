from pathlib import Path

import pytest

from tuneflow_runner.interfaces import RunContext, RunnerError
from tuneflow_runner.jobspec import JobSpec
from tuneflow_runner.stages import upload as upload_mod
from tuneflow_runner.uploaders import hf_hub as hf_mod

FIXTURES = Path(__file__).parent / "fixtures" / "export"
RUN_ID = "run_export_test"


class FakeReporter:
    def __init__(self):
        self.events = []

    def status(self, status, message=""):
        self.events.append(("status", status, message))

    def log(self, line, level="info"):
        self.events.append(("log", line, level))

    def metric(self, step, **values): ...

    def artifact(self, kind, uri, size_bytes=None, meta=None):
        self.events.append(("artifact", kind, uri, size_bytes, meta))

    def failure(self, code, detail):
        self.events.append(("failure", code, detail))

    def artifacts(self):
        return [e for e in self.events if e[0] == "artifact"]


def make_ctx(tmp_path, outputs):
    data = JobSpec.model_validate_json((FIXTURES / "spec.json").read_text()).model_dump(mode="json")
    data["outputs"] = outputs
    ctx = RunContext(spec=JobSpec.model_validate(data), workdir=tmp_path, reporter=FakeReporter())
    merged = tmp_path / "merged"
    merged.mkdir()
    (merged / "model.safetensors").write_bytes(b"m" * 7)
    ctx.merged_dir = merged
    gguf = tmp_path / "gguf"
    gguf.mkdir()
    (gguf / "model-q4_k_m.gguf").write_bytes(b"g" * 5)
    (gguf / "Modelfile").write_text("FROM ./model-q4_k_m.gguf\n")
    ctx.gguf_files = [gguf / "model-q4_k_m.gguf"]
    ctx.modelfile = gguf / "Modelfile"
    return ctx


class Unauthorized(Exception):
    pass


class FailingHfApi:
    def __init__(self, token=None, **kwargs):
        self.token = token

    def create_repo(self, repo_id, **kwargs):
        raise Unauthorized(f"401 Client Error: Unauthorized for url (token {self.token})")


def test_partial_upload_failure_reports_which_output(tmp_path, monkeypatch):
    monkeypatch.setattr(hf_mod, "HfApi", FailingHfApi)
    monkeypatch.setenv("TF_HF_TOKEN", "hf_supersecret")
    dest = tmp_path / "dest"
    ctx = make_ctx(
        tmp_path,
        [
            {"type": "hf_hub", "repo_id": "my-team/support-bot", "token_env": "TF_HF_TOKEN"},
            {"type": "local", "path": str(dest)},
        ],
    )

    with pytest.raises(RunnerError) as exc:
        upload_mod.upload(ctx)

    # The failing output is named, with its cause, and the token never shows.
    assert exc.value.code == "upload_failed"
    assert "hf_hub(my-team/support-bot)" in exc.value.detail
    assert "401" in exc.value.detail
    assert "hf_supersecret" not in exc.value.detail
    assert "local" not in exc.value.detail
    # The local output after it was still attempted and reported.
    assert (dest / RUN_ID / "model-q4_k_m.gguf").exists()
    arts = ctx.reporter.artifacts()
    assert {a[1] for a in arts} == {"merged", "gguf", "modelfile"}
    assert all(a[4]["output"] == f"local({dest})" for a in arts)
    gguf = next(a for a in arts if a[1] == "gguf")
    assert gguf[2] == str(dest / RUN_ID / "model-q4_k_m.gguf")
    assert gguf[3] == 5 and gguf[4]["quant"] == "q4_k_m"


def test_every_failed_output_is_listed(tmp_path, monkeypatch):
    monkeypatch.setattr(hf_mod, "HfApi", FailingHfApi)
    monkeypatch.setenv("TF_HF_TOKEN", "x")
    monkeypatch.delenv("TF_GDRIVE_TOKEN", raising=False)
    ctx = make_ctx(
        tmp_path,
        [
            {"type": "hf_hub", "repo_id": "a/b", "token_env": "TF_HF_TOKEN"},
            {"type": "gdrive", "folder_id": "F1", "token_env": "TF_GDRIVE_TOKEN"},
        ],
    )
    with pytest.raises(RunnerError) as exc:
        upload_mod.upload(ctx)
    assert exc.value.detail.startswith("failed outputs: ")
    assert "hf_hub(a/b)" in exc.value.detail and "gdrive(F1)" in exc.value.detail


def test_all_outputs_succeed(tmp_path):
    dest = tmp_path / "dest"
    ctx = make_ctx(tmp_path, [{"type": "local", "path": str(dest)}])
    upload_mod.upload(ctx)
    assert (dest / RUN_ID / "merged" / "model.safetensors").exists()
    assert (dest / RUN_ID / "Modelfile").exists()
    assert len(ctx.reporter.artifacts()) == 3


def test_adapter_uploaded_when_not_merged(tmp_path):
    dest = tmp_path / "dest"
    ctx = make_ctx(tmp_path, [{"type": "local", "path": str(dest)}])
    adapter = tmp_path / "adapter"
    adapter.mkdir()
    (adapter / "adapter_model.safetensors").write_bytes(b"a")
    ctx.adapter_dir, ctx.merged_dir, ctx.gguf_files, ctx.modelfile = adapter, None, [], None
    upload_mod.upload(ctx)
    [art] = ctx.reporter.artifacts()
    assert art[1] == "adapter"
    assert (dest / RUN_ID / "adapter" / "adapter_model.safetensors").exists()


def test_nothing_to_upload_is_unknown_error(tmp_path):
    ctx = make_ctx(tmp_path, [{"type": "local", "path": str(tmp_path / "d")}])
    ctx.merged_dir, ctx.gguf_files, ctx.modelfile = None, [], None
    with pytest.raises(RunnerError) as exc:
        upload_mod.upload(ctx)
    assert exc.value.code == "unknown"


def test_adapter_and_compare_uploaded_alongside_merged_model(tmp_path):
    """Regression (smoke test): the merged model replaced the adapter, and compare.json was
    never uploaded, so the output folder lacked both."""
    dest = tmp_path / "dest"
    ctx = make_ctx(tmp_path, [{"type": "local", "path": str(dest)}])
    adapter = tmp_path / "adapter"
    adapter.mkdir()
    (adapter / "adapter_config.json").write_text("{}")
    ctx.adapter_dir = adapter
    compare = tmp_path / "compare"
    compare.mkdir()
    (compare / "compare.json").write_text("[]")
    ctx.compare_file = compare / "compare.json"

    upload_mod.upload(ctx)

    assert (dest / RUN_ID / "adapter" / "adapter_config.json").exists()
    assert (dest / RUN_ID / "merged" / "model.safetensors").exists()
    assert (dest / RUN_ID / "compare.json").exists()
    kinds = [a[1] for a in ctx.reporter.artifacts()]
    assert kinds == ["merged", "adapter", "gguf", "modelfile", "compare"]


def test_full_finetune_model_uploaded_once(tmp_path):
    """A full fine-tune's merged_dir is its adapter_dir: upload that folder only once."""
    dest = tmp_path / "dest"
    ctx = make_ctx(tmp_path, [{"type": "local", "path": str(dest)}])
    data = ctx.spec.model_dump(mode="json")
    data["method"]["type"] = "full"
    ctx.spec = type(ctx.spec).model_validate(data)
    ctx.adapter_dir = ctx.merged_dir
    upload_mod.upload(ctx)
    assert [a[1] for a in ctx.reporter.artifacts()] == ["merged", "gguf", "modelfile"]


def test_upload_error_is_redacted_before_it_is_cut(tmp_path, monkeypatch, no_secret_part):
    secret = "cb_" + "CALLBACKSECRET" * 4
    monkeypatch.setenv("TF_CALLBACK_TOKEN", secret)
    monkeypatch.setenv("TF_HF_TOKEN", "hf_supersecret")
    limit = upload_mod.MAX_ERROR_CHARS

    class LeakyHfApi(FailingHfApi):
        def create_repo(self, repo_id, **kwargs):
            raise Unauthorized("z" * (limit - 30) + secret)

    monkeypatch.setattr(hf_mod, "HfApi", LeakyHfApi)
    ctx = make_ctx(
        tmp_path, [{"type": "hf_hub", "repo_id": "a/b", "token_env": "TF_HF_TOKEN"}]
    )
    with pytest.raises(RunnerError) as exc:
        upload_mod.upload(ctx)
    no_secret_part(secret, exc.value.detail)
    for event in ctx.reporter.events:
        no_secret_part(secret, repr(event))
