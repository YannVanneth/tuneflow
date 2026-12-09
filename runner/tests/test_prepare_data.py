import json
from pathlib import Path

import httpx
import pytest
import respx

from tuneflow_runner import download as download_mod
from tuneflow_runner.download import download
from tuneflow_runner.interfaces import RunContext, RunnerError
from tuneflow_runner.jobspec import JobSpec
from tuneflow_runner.stages.prepare_data import prepare_data

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "packages/jobspec/examples/qlora-sft.json"
DATA = Path(__file__).parent / "fixtures/data"


class FakeReporter:
    def __init__(self):
        self.events: list[tuple] = []

    def status(self, status, message=""):
        self.events.append(("status", status, message))

    def log(self, line, level="info"):
        self.events.append(("log", line, level))

    def metric(self, step, **values):
        self.events.append(("metric", step, values))

    def artifact(self, kind, uri, size_bytes=None, meta=None):
        self.events.append(("artifact", kind, uri, size_bytes, meta))

    def failure(self, code, detail):
        self.events.append(("failure", code, detail))


class ExplodingEngine:
    """Any use of the engine (which would load or download a model) fails the test."""

    name = "exploding"

    def __getattribute__(self, item):
        if item == "name":
            return "exploding"
        raise AssertionError(f"engine.{item} must not be used while preparing data")


def make_ctx(tmp_path, data_file: Path, fmt: str, eval_split=0.05, seed=42) -> RunContext:
    raw = json.loads(EXAMPLE.read_text())
    raw["data"] = {"url": data_file.as_uri(), "format": fmt, "eval_split": eval_split}
    raw["post"]["compare_questions_url"] = None  # these tests are about the dataset
    raw["train"]["seed"] = seed
    workdir = tmp_path / "work"
    workdir.mkdir(exist_ok=True)
    return RunContext(spec=JobSpec.model_validate(raw), workdir=workdir, reporter=FakeReporter())


def write_jsonl(path: Path, rows: list) -> Path:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return path


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


# --- Review Focus #2 -------------------------------------------------------------------


def test_bad_line_fails_before_model_download(tmp_path):
    ctx = make_ctx(tmp_path, DATA / "bad_line3.jsonl", "text")
    ctx.engine = ExplodingEngine()

    with pytest.raises(RunnerError) as err:
        prepare_data(ctx)

    assert err.value.code == "bad_data"
    assert "line 3" in err.value.detail
    assert ctx.dataset is None
    assert ctx.model_handle is None


def test_missing_column_names_its_line(tmp_path):
    ctx = make_ctx(tmp_path, DATA / "preference_missing_rejected.jsonl", "preference")
    with pytest.raises(RunnerError) as err:
        prepare_data(ctx)
    assert err.value.code == "bad_data"
    assert "line 2" in err.value.detail
    assert "rejected" in err.value.detail


def test_empty_file_is_bad_data(tmp_path):
    ctx = make_ctx(tmp_path, DATA / "empty.jsonl", "chat")
    with pytest.raises(RunnerError) as err:
        prepare_data(ctx)
    assert err.value.code == "bad_data"
    assert "empty" in err.value.detail


def test_blank_lines_only_is_bad_data(tmp_path):
    f = tmp_path / "blank.jsonl"
    f.write_text("\n  \n\n")
    with pytest.raises(RunnerError) as err:
        prepare_data(make_ctx(tmp_path, f, "text"))
    assert err.value.code == "bad_data"


def test_non_object_line_is_bad_data(tmp_path):
    f = tmp_path / "list.jsonl"
    f.write_text('{"text": "ok"}\n["not", "an", "object"]\n')
    with pytest.raises(RunnerError) as err:
        prepare_data(make_ctx(tmp_path, f, "text"))
    assert err.value.code == "bad_data"
    assert "line 2" in err.value.detail


def test_detail_does_not_echo_row_content(tmp_path):
    f = write_jsonl(tmp_path / "d.jsonl", [{"text": "ok"}, {"txet": "hf_SECRET_IN_DATA"}])
    with pytest.raises(RunnerError) as err:
        prepare_data(make_ctx(tmp_path, f, "text"))
    assert "hf_SECRET_IN_DATA" not in err.value.detail


# --- formats -----------------------------------------------------------------------------


def test_chat_is_kept_canonical(tmp_path):
    ctx = make_ctx(tmp_path, DATA / "chat.jsonl", "chat", eval_split=0.25)
    prepare_data(ctx)

    d = ctx.dataset
    assert d.format == "chat"
    assert (d.n_train, d.n_eval) == (3, 1)
    rows = read_jsonl(d.train_path) + read_jsonl(d.eval_path)
    assert all(set(r) == {"messages"} for r in rows)
    assert {"role": "assistant", "content": "Phnom Penh."} in [
        m for r in rows for m in r["messages"]
    ]


def test_sharegpt_is_normalised(tmp_path):
    ctx = make_ctx(tmp_path, DATA / "sharegpt.jsonl", "chat", eval_split=0.5)
    prepare_data(ctx)

    rows = read_jsonl(ctx.dataset.train_path) + read_jsonl(ctx.dataset.eval_path)
    first = next(r for r in rows if r["messages"][0]["role"] == "system")
    assert first == {
        "messages": [
            {"role": "system", "content": "Be brief."},
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi there."},
        ]
    }


def test_chat_with_unknown_role_is_bad_data(tmp_path):
    f = write_jsonl(
        tmp_path / "d.jsonl",
        [{"conversations": [{"from": "robot", "value": "beep"}, {"from": "gpt", "value": "x"}]}],
    )
    with pytest.raises(RunnerError) as err:
        prepare_data(make_ctx(tmp_path, f, "chat"))
    assert err.value.code == "bad_data"
    assert "line 1" in err.value.detail


def test_chat_without_assistant_reply_is_bad_data(tmp_path):
    f = write_jsonl(tmp_path / "d.jsonl", [{"messages": [{"role": "user", "content": "hi"}]}])
    with pytest.raises(RunnerError) as err:
        prepare_data(make_ctx(tmp_path, f, "chat"))
    assert err.value.code == "bad_data"


def test_instruction_to_messages(tmp_path):
    ctx = make_ctx(tmp_path, DATA / "instruction.jsonl", "instruction", eval_split=0.5)
    prepare_data(ctx)

    assert ctx.dataset.format == "instruction"
    rows = read_jsonl(ctx.dataset.train_path) + read_jsonl(ctx.dataset.eval_path)
    assert sorted(rows, key=lambda r: r["messages"][1]["content"]) == [
        {
            "messages": [
                {"role": "user", "content": "Translate to French.\n\nGood morning"},
                {"role": "assistant", "content": "Bonjour"},
            ]
        },
        {
            "messages": [
                {"role": "user", "content": "Name a primary colour."},
                {"role": "assistant", "content": "Red"},
            ]
        },
    ]


def test_instruction_requires_output(tmp_path):
    f = write_jsonl(tmp_path / "d.jsonl", [{"instruction": "Do it."}])
    with pytest.raises(RunnerError) as err:
        prepare_data(make_ctx(tmp_path, f, "instruction"))
    assert err.value.code == "bad_data"
    assert "output" in err.value.detail


def test_preference_requires_three_columns(tmp_path):
    good = {"prompt": "p", "chosen": "c", "rejected": "r"}
    for missing in ("prompt", "chosen", "rejected"):
        row = {k: v for k, v in good.items() if k != missing}
        f = write_jsonl(tmp_path / f"{missing}.jsonl", [good, row])
        with pytest.raises(RunnerError) as err:
            prepare_data(make_ctx(tmp_path, f, "preference"))
        assert err.value.code == "bad_data"
        assert "line 2" in err.value.detail
        assert missing in err.value.detail

    f = write_jsonl(tmp_path / "ok.jsonl", [good, good])
    ctx = make_ctx(tmp_path, f, "preference")
    prepare_data(ctx)
    assert read_jsonl(ctx.dataset.train_path) == [good]


def test_text_rows_are_kept(tmp_path):
    f = write_jsonl(tmp_path / "d.jsonl", [{"text": f"row {i}", "extra": 1} for i in range(10)])
    ctx = make_ctx(tmp_path, f, "text", eval_split=0.2)
    prepare_data(ctx)
    rows = read_jsonl(ctx.dataset.train_path) + read_jsonl(ctx.dataset.eval_path)
    assert sorted(r["text"] for r in rows) == sorted(f"row {i}" for i in range(10))
    assert all(set(r) == {"text"} for r in rows)


def test_wrong_type_is_bad_data(tmp_path):
    f = write_jsonl(tmp_path / "d.jsonl", [{"text": 42}])
    with pytest.raises(RunnerError) as err:
        prepare_data(make_ctx(tmp_path, f, "text"))
    assert err.value.code == "bad_data"


# --- split -------------------------------------------------------------------------------


def test_split_is_deterministic_for_seed(tmp_path):
    f = write_jsonl(tmp_path / "d.jsonl", [{"text": f"row {i}"} for i in range(50)])

    def split(seed):
        out = tmp_path / f"seed{seed}"
        out.mkdir()
        ctx = make_ctx(out, f, "text", eval_split=0.2, seed=seed)
        prepare_data(ctx)
        return read_jsonl(ctx.dataset.train_path), read_jsonl(ctx.dataset.eval_path)

    a = split(1)
    tmp_path.joinpath("again").mkdir()
    b_ctx = make_ctx(tmp_path / "again", f, "text", eval_split=0.2, seed=1)
    prepare_data(b_ctx)
    b = read_jsonl(b_ctx.dataset.train_path), read_jsonl(b_ctx.dataset.eval_path)
    c = split(2)

    assert a == b
    assert len(a[1]) == 10 and len(a[0]) == 40
    assert a[1] != c[1]


@pytest.mark.parametrize("n", [2, 3, 10])
def test_small_dataset_keeps_one_in_each_split(tmp_path, n):
    f = write_jsonl(tmp_path / "d.jsonl", [{"text": f"row {i}"} for i in range(n)])
    ctx = make_ctx(tmp_path, f, "text", eval_split=0.01)
    prepare_data(ctx)
    assert ctx.dataset.n_eval >= 1 and ctx.dataset.n_train >= 1
    assert ctx.dataset.n_train + ctx.dataset.n_eval == n


def test_single_row_has_no_eval_split(tmp_path):
    f = write_jsonl(tmp_path / "d.jsonl", [{"text": "only"}])
    ctx = make_ctx(tmp_path, f, "text", eval_split=0.5)
    prepare_data(ctx)
    assert (ctx.dataset.n_train, ctx.dataset.n_eval) == (1, 0)
    assert ctx.dataset.eval_path is None


def test_zero_eval_split_holds_nothing_out(tmp_path):
    f = write_jsonl(tmp_path / "d.jsonl", [{"text": f"row {i}"} for i in range(5)])
    ctx = make_ctx(tmp_path, f, "text", eval_split=0.0)
    prepare_data(ctx)
    assert (ctx.dataset.n_train, ctx.dataset.n_eval) == (5, 0)
    assert ctx.dataset.eval_path is None


def test_reports_counts(tmp_path):
    ctx = make_ctx(tmp_path, DATA / "chat.jsonl", "chat", eval_split=0.25)
    prepare_data(ctx)
    logs = [e[1] for e in ctx.reporter.events if e[0] == "log"]
    assert any("3" in line and "1" in line for line in logs)


# --- download ----------------------------------------------------------------------------


@respx.mock
def test_download_streams_https(tmp_path):
    respx.get("https://data.example/train.jsonl").mock(
        return_value=httpx.Response(200, content=b'{"text": "hi"}\n')
    )
    out = download("https://data.example/train.jsonl", tmp_path / "sub" / "raw.jsonl")
    assert out.read_bytes() == b'{"text": "hi"}\n'


def test_download_file_url(tmp_path):
    out = download((DATA / "chat.jsonl").as_uri(), tmp_path / "raw.jsonl")
    assert out.read_text() == (DATA / "chat.jsonl").read_text()


def test_download_missing_file_fails(tmp_path):
    with pytest.raises(RunnerError) as err:
        download((tmp_path / "nope.jsonl").as_uri(), tmp_path / "raw.jsonl")
    assert err.value.code == "download_failed"


def test_download_unsupported_scheme_fails(tmp_path):
    with pytest.raises(RunnerError) as err:
        download("ftp://example/x.jsonl", tmp_path / "raw.jsonl")
    assert err.value.code == "download_failed"


@respx.mock
def test_download_retries_then_fails_with_download_failed(tmp_path, monkeypatch):
    sleeps: list[float] = []
    monkeypatch.setattr(download_mod.time, "sleep", sleeps.append)
    route = respx.get("https://data.example/train.jsonl").mock(
        return_value=httpx.Response(503)
    )

    with pytest.raises(RunnerError) as err:
        download("https://data.example/train.jsonl?X-Amz-Signature=sekret", tmp_path / "raw.jsonl")

    assert err.value.code == "download_failed"
    assert route.call_count == 4  # first try + 3 retries
    assert len(sleeps) == 3
    assert "sekret" not in err.value.detail  # signed URL query strings stay out of events
    assert not (tmp_path / "raw.jsonl").exists()


@respx.mock
def test_download_recovers_after_transient_error(tmp_path, monkeypatch):
    monkeypatch.setattr(download_mod.time, "sleep", lambda s: None)
    respx.get("https://data.example/t.jsonl").mock(
        side_effect=[httpx.ConnectError("boom"), httpx.Response(200, content=b"ok")]
    )
    assert download("https://data.example/t.jsonl", tmp_path / "t").read_bytes() == b"ok"


@respx.mock
def test_download_does_not_retry_client_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(download_mod.time, "sleep", lambda s: None)
    route = respx.get("https://data.example/t.jsonl").mock(return_value=httpx.Response(403))
    with pytest.raises(RunnerError) as err:
        download("https://data.example/t.jsonl", tmp_path / "t")
    assert err.value.code == "download_failed"
    assert "403" in err.value.detail
    assert route.call_count == 1


@respx.mock
def test_prepare_data_download_failure_is_download_failed(tmp_path, monkeypatch):
    monkeypatch.setattr(download_mod.time, "sleep", lambda s: None)
    respx.get("https://data.example/t.jsonl").mock(return_value=httpx.Response(500))
    ctx = make_ctx(tmp_path, DATA / "chat.jsonl", "chat")
    ctx.spec.data.url = "https://data.example/t.jsonl"
    with pytest.raises(RunnerError) as err:
        prepare_data(ctx)
    assert err.value.code == "download_failed"


@respx.mock
def test_download_has_an_overall_deadline(tmp_path, monkeypatch):
    """A trickling server must not hold the GPU forever, even if every read is quick."""
    clock = iter(range(0, 10_000, 100))
    monkeypatch.setattr(download_mod.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(download_mod.time, "sleep", lambda s: None)
    monkeypatch.setattr(download_mod, "CHUNK_BYTES", 1)
    route = respx.get("https://data.example/slow.jsonl").mock(
        return_value=httpx.Response(200, content=b"x" * 50)
    )
    with pytest.raises(RunnerError) as err:
        download("https://data.example/slow.jsonl", tmp_path / "raw.jsonl", deadline_s=1000)
    assert err.value.code == "download_failed"
    assert "took longer than" in err.value.detail
    assert route.call_count == 1  # past the deadline there is no retry
    assert not (tmp_path / "raw.jsonl").exists()


def test_download_deadline_defaults_to_two_hours():
    assert download_mod.DEADLINE_SECONDS == 2 * 3600
