import json
from pathlib import Path

import httpx
import pytest
import respx

from tuneflow_runner.interfaces import PreparedData, RunContext, RunnerError
from tuneflow_runner.jobspec import JobSpec
from tuneflow_runner.stages.compare import compare, compare_url, post_compare_rows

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


class FakeEngine:
    name = "fake"

    def __init__(self):
        self.calls: list[tuple[list[str], bool]] = []

    def generate(self, ctx, prompts, use_adapter, max_new_tokens=256):
        self.calls.append((list(prompts), use_adapter))
        tag = "after" if use_adapter else "before"
        return [f"{tag}: {p}" for p in prompts]


def make_ctx(tmp_path, questions_url: str | None) -> RunContext:
    raw = json.loads(EXAMPLE.read_text())
    raw["post"]["compare_questions_url"] = questions_url
    ctx = RunContext(
        spec=JobSpec.model_validate(raw), workdir=tmp_path, reporter=FakeReporter()
    )
    ctx.engine = FakeEngine()
    ctx.dataset = PreparedData("chat", tmp_path / "train.jsonl", None, 1, 0)
    return ctx


def test_compare_writes_before_and_after(tmp_path):
    ctx = make_ctx(tmp_path, (DATA / "questions.jsonl").as_uri())

    compare(ctx)

    q1, q2 = "What is the capital of Cambodia?", "How do I reset my password?"
    assert ctx.engine.calls == [([q1, q2], False), ([q1, q2], True)]
    assert ctx.compare_file is not None
    assert json.loads(ctx.compare_file.read_text()) == [
        {"question": q1, "before": f"before: {q1}", "after": f"after: {q1}"},
        {"question": q2, "before": f"before: {q2}", "after": f"after: {q2}"},
    ]
    artifacts = [e for e in ctx.reporter.events if e[0] == "artifact"]
    assert len(artifacts) == 1
    _, kind, uri, size, meta = artifacts[0]
    assert kind == "compare"
    assert uri == ctx.compare_file.as_uri()
    assert size == ctx.compare_file.stat().st_size
    assert meta == {"questions": 2}


def test_compare_skips_without_questions(tmp_path):
    ctx = make_ctx(tmp_path, None)
    compare(ctx)
    assert ctx.engine.calls == []
    assert ctx.compare_file is None


def test_compare_bad_question_line_is_bad_data(tmp_path):
    f = tmp_path / "q.jsonl"
    f.write_text('{"question": "ok?"}\n{"q": "missing"}\n')
    ctx = make_ctx(tmp_path, f.as_uri())
    with pytest.raises(RunnerError) as err:
        compare(ctx)
    assert err.value.code == "bad_data"
    assert "line 2" in err.value.detail
    assert ctx.engine.calls == []


def test_compare_empty_questions_is_bad_data(tmp_path):
    f = tmp_path / "q.jsonl"
    f.write_text("")
    with pytest.raises(RunnerError) as err:
        compare(make_ctx(tmp_path, f.as_uri()))
    assert err.value.code == "bad_data"


def test_compare_needs_a_trained_model(tmp_path):
    ctx = make_ctx(tmp_path, (DATA / "questions.jsonl").as_uri())
    ctx.engine = None
    with pytest.raises(RunnerError) as err:
        compare(ctx)
    assert err.value.code == "unknown"


def test_compare_rejects_mismatched_answer_count(tmp_path):
    ctx = make_ctx(tmp_path, (DATA / "questions.jsonl").as_uri())
    ctx.engine.generate = lambda ctx, prompts, use_adapter, max_new_tokens=256: ["only one"]
    with pytest.raises(RunnerError) as err:
        compare(ctx)
    assert err.value.code == "unknown"


def test_compare_works_with_a_relative_workdir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ctx = make_ctx(Path("work"), (DATA / "questions.jsonl").as_uri())
    compare(ctx)
    [artifact] = [e for e in ctx.reporter.events if e[0] == "artifact"]
    assert artifact[2] == (tmp_path / "work/compare/compare.json").as_uri()


def test_compare_url_replaces_events_suffix():
    assert (
        compare_url("https://tf.example.com/api/runner/runs/run_1/events")
        == "https://tf.example.com/api/runner/runs/run_1/compare"
    )
    assert (
        compare_url("https://tf.example.com/api/runner/runs/run_1/events/")
        == "https://tf.example.com/api/runner/runs/run_1/compare"
    )
    assert (
        compare_url("https://tf.example.com/api/runner/callback")
        == "https://tf.example.com/api/runner/callback/compare"
    )


@respx.mock
def test_compare_posts_rows_with_bearer_token(tmp_path, monkeypatch):
    monkeypatch.setenv("TF_CALLBACK_TOKEN", "cb_secret_token_123")
    ctx = make_ctx(tmp_path, (DATA / "questions.jsonl").as_uri())
    ctx.spec.callback.url = "https://tf.example.com/api/runner/runs/run_1/events"
    route = respx.post("https://tf.example.com/api/runner/runs/run_1/compare").mock(
        return_value=httpx.Response(200, json={"ok": True, "count": 2})
    )

    compare(ctx)

    assert route.call_count == 1
    req = route.calls[0].request
    assert req.headers["authorization"] == "Bearer cb_secret_token_123"
    body = json.loads(req.content)
    q1, q2 = "What is the capital of Cambodia?", "How do I reset my password?"
    assert body == {
        "rows": [
            {"question": q1, "before": f"before: {q1}", "after": f"after: {q1}"},
            {"question": q2, "before": f"before: {q2}", "after": f"after: {q2}"},
        ]
    }


@respx.mock
def test_compare_post_caps_rows_truncates_and_redacts_before_cut(tmp_path, monkeypatch):
    secret = "hf_super_secret_token_987654"
    monkeypatch.setenv("TF_CALLBACK_TOKEN", "cb_secret_token_123")
    monkeypatch.setenv("TF_HF_TOKEN", secret)
    ctx = make_ctx(tmp_path, None)
    ctx.spec.callback.url = "https://tf.example.com/api/runner/runs/run_1/events"
    route = respx.post("https://tf.example.com/api/runner/runs/run_1/compare").mock(
        return_value=httpx.Response(200, json={"ok": True})
    )

    # Put the secret straddling the 8,000 char boundary so redaction must run BEFORE truncation.
    long_before = "A" * 7990 + secret + "Z" * 500
    long_after = "B" * 9000 + " cb_secret_token_123"
    rows = [
        {"question": f"Q{i} {secret}", "before": long_before, "after": long_after}
        for i in range(250)
    ]

    post_compare_rows(ctx, rows)

    assert route.call_count == 1
    sent = json.loads(route.calls[0].request.content)["rows"]
    assert len(sent) == 200
    assert secret not in sent[0]["question"]
    assert "***" in sent[0]["question"]
    assert len(sent[0]["before"]) == 8000
    assert secret not in sent[0]["before"]
    assert sent[0]["before"].startswith("A" * 7990 + "***")
    assert len(sent[0]["after"]) == 8000
    assert "cb_secret_token_123" not in sent[0]["after"]


@respx.mock
@pytest.mark.parametrize(
    "effect",
    [
        httpx.Response(500, text="boom"),
        httpx.Response(409, json={"detail": "ended"}),
        httpx.ConnectError("offline"),
    ],
)
def test_compare_post_failure_logs_and_never_fails_run(tmp_path, monkeypatch, effect):
    monkeypatch.setenv("TF_CALLBACK_TOKEN", "cb_secret_token_123")
    ctx = make_ctx(tmp_path, (DATA / "questions.jsonl").as_uri())
    ctx.spec.callback.url = "https://tf.example.com/api/runner/runs/run_1/events"
    respx.post("https://tf.example.com/api/runner/runs/run_1/compare").mock(side_effect=effect)

    # Must not raise.
    compare(ctx)

    assert ctx.compare_file is not None and ctx.compare_file.is_file()
    warnings = [e for e in ctx.reporter.events if e[0] == "log" and e[2] == "warning"]
    assert warnings, ctx.reporter.events
    assert "cb_secret_token_123" not in warnings[0][1]
