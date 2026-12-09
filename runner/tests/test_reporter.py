import io
import json
from pathlib import Path

import httpx
import pytest
import respx

from tuneflow_runner import pipeline
from tuneflow_runner.events import RunnerEvent
from tuneflow_runner.heartbeat import Heartbeat
from tuneflow_runner.interfaces import STAGES as STAGE_NAMES
from tuneflow_runner.interfaces import RunContext
from tuneflow_runner.jobspec import JobSpec
from tuneflow_runner.redact import Redactor
from tuneflow_runner.reporter import HttpReporter, JsonlReporter, make_reporter

EXAMPLE = Path(__file__).resolve().parents[2] / "packages/jobspec/examples/qlora-sft.json"
CALLBACK = "https://tf.example.com/api/runner/callback"


def make_spec() -> JobSpec:
    data = json.loads(EXAMPLE.read_text())
    data["engine"] = "trl"
    return JobSpec.model_validate(data)


@pytest.fixture
def stages(monkeypatch):
    monkeypatch.setattr(pipeline, "STAGES", [(n, pipeline._placeholder) for n in STAGE_NAMES])
    return pipeline


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("TF_CALLBACK_TOKEN", "cb_TOKEN456")
    monkeypatch.setenv("TF_HF_TOKEN", "hf_SECRET123")
    monkeypatch.setenv("TF_GDRIVE_TOKEN", "ya29.DRIVE789")


def sent_events(route) -> list[dict]:
    """Events from requests the callback accepted (2xx), in send order."""
    out = []
    for call in route.calls:
        if call.response.status_code < 300:
            out.extend(json.loads(call.request.content)["events"])
    return out


def fast_reporter(spec, **kw) -> HttpReporter:
    return HttpReporter(
        spec.callback.url,
        "cb_TOKEN456",
        spec.run_id,
        redactor=Redactor.from_spec(spec),
        backoff_initial=0.01,
        backoff_max=0.05,
        **kw,
    )


@respx.mock
def test_reporter_survives_callback_outage(stages, env, tmp_path):
    route = respx.post(CALLBACK).mock(
        side_effect=[httpx.Response(503)] * 3 + [httpx.Response(200)] * 50
    )
    spec = make_spec()
    reporter = fast_reporter(spec)

    def train(ctx):
        for step in range(5):
            ctx.reporter.metric(step, loss=1.0 / (step + 1))
            ctx.reporter.log(f"step {step}")

    stages.register_stage("load_and_train", train)
    code = stages.run_pipeline(RunContext(spec=spec, workdir=tmp_path, reporter=reporter))
    assert reporter.close(timeout=10) is True

    assert code == 0
    events = sent_events(route)
    assert [e["seq"] for e in events] == list(range(len(events)))
    assert events[-1]["kind"] == "status" and events[-1]["status"] == "succeeded"
    assert sum(1 for e in events if e["kind"] == "metric") == 5
    for e in events:
        RunnerEvent.model_validate(e)
    assert all(c.request.headers["authorization"] == "Bearer cb_TOKEN456" for c in route.calls)


@respx.mock
def test_dead_callback_never_fails_or_hangs_the_run(stages, env, tmp_path):
    respx.post(CALLBACK).mock(side_effect=httpx.ConnectError("down"))
    spec = make_spec()
    reporter = fast_reporter(spec)
    code = stages.run_pipeline(RunContext(spec=spec, workdir=tmp_path, reporter=reporter))
    assert code == 0
    assert reporter.close(timeout=0.3) is False  # gave up flushing, did not raise


def test_queue_drops_oldest_logs_first(env):
    spec = make_spec()
    reporter = HttpReporter(CALLBACK, "t", spec.run_id, max_queue=5, start=False)
    reporter.status("starting")
    for i in range(10):
        reporter.log(f"line {i}")
    reporter.metric(1, loss=0.5)
    kinds = [(e["kind"], e.get("line")) for e in reporter.pending()]
    assert len(kinds) == 5
    assert kinds[0] == ("status", None)
    assert kinds[-1] == ("metric", None)
    assert [line for k, line in kinds if k == "log"] == ["line 7", "line 8", "line 9"]


@respx.mock
def test_secret_values_never_leave_the_runner(stages, env, tmp_path):
    route = respx.post(CALLBACK).mock(return_value=httpx.Response(200))
    spec = make_spec()
    reporter = fast_reporter(spec)

    def leaky(ctx):
        ctx.reporter.log("env: TF_HF_TOKEN=hf_SECRET123 TF_GDRIVE_TOKEN=ya29.DRIVE789")
        ctx.reporter.artifact(
            "adapter", "https://hf.co/x?token=hf_SECRET123", meta={"t": "hf_SECRET123"}
        )
        raise Exception("401 for token hf_SECRET123")  # noqa: TRY002 - any exception type

    stages.register_stage("prepare_data", leaky)
    stages.run_pipeline(RunContext(spec=spec, workdir=tmp_path, reporter=reporter))
    assert reporter.close(timeout=5)

    bodies = [c.request.content.decode() for c in route.calls]
    assert bodies
    for secret in ("hf_SECRET123", "ya29.DRIVE789", "cb_TOKEN456"):
        assert all(secret not in b for b in bodies)
    [failure] = [e for e in sent_events(route) if e["kind"] == "failure"]
    assert "***" in failure["detail"]


def test_redactor_scrubs_nested_values_and_encoded_forms(env):
    r = Redactor.from_spec(make_spec())
    assert r("a hf_SECRET123 b") == "a *** b"
    assert r.scrub({"x": ["hf_SECRET123", 3], "y": "cb_TOKEN456"}) == {"x": ["***", 3], "y": "***"}
    url_safe = Redactor(["a/b+c=secret"])
    assert url_safe("q=a%2Fb%2Bc%3Dsecret") == "q=***"
    # Values too short to be real secrets would mangle every line, so they are left alone.
    assert Redactor(["1"])("1 2 3") == "1 2 3"


def test_jsonl_reporter_writes_valid_events():
    buf = io.StringIO()
    rep = JsonlReporter(buf, run_id="run_1")
    rep.status("starting")
    rep.metric(3, loss=0.25)
    rep.heartbeat(gpu_util=None, gpu_mem_used_mb=None, gpu_mem_total_mb=None)
    rep.close()
    lines = [json.loads(line) for line in buf.getvalue().splitlines()]
    assert [e["seq"] for e in lines] == [0, 1, 2]
    for e in lines:
        RunnerEvent.model_validate(e)


def test_non_finite_metrics_are_dropped_not_sent_as_invalid_json():
    buf = io.StringIO()
    rep = JsonlReporter(buf, run_id="run_1")
    rep.metric(7, loss=float("nan"), lr=0.001)
    events = [json.loads(line) for line in buf.getvalue().splitlines()]  # strict JSON parse
    assert events[0]["kind"] == "log" and "loss" in events[0]["line"]
    assert events[1]["values"] == {"lr": 0.001}


def test_make_reporter_local_uses_jsonl(env):
    assert isinstance(make_reporter(make_spec(), local=True), JsonlReporter)


def test_make_reporter_remote_needs_callback_token(monkeypatch):
    monkeypatch.delenv("TF_CALLBACK_TOKEN", raising=False)
    from tuneflow_runner.interfaces import RunnerError

    with pytest.raises(RunnerError) as err:
        make_reporter(make_spec(), local=False)
    assert err.value.code == "unsupported_config"


def test_heartbeat_sends_nulls_without_gpu():
    buf = io.StringIO()
    rep = JsonlReporter(buf, run_id="run_1")
    hb = Heartbeat(rep, interval=0.01)
    hb.start()
    hb.stop()
    events = [json.loads(line) for line in buf.getvalue().splitlines()]
    assert events and events[0]["kind"] == "heartbeat"
    assert "gpu_util" in events[0]


def test_redactor_matches_percent_encoding_in_any_case():
    r = Redactor(["a/b+c=secret"])
    assert r("q=a%2fb%2bc%3dsecret") == "q=***"
    assert r("q=a%2Fb%2bc%3Dsecret") == "q=***"


def test_redactor_covers_hf_and_tf_secret_env_vars():
    environ = {
        "TF_CALLBACK_TOKEN": "cb_TOKEN456",
        "HF_TOKEN": "hf_ambient111",
        "HUGGING_FACE_HUB_TOKEN": "hf_ambient222",
        "TF_EXTRA_TOKEN": "tok_extra333",
        "TF_STORAGE_KEY": "key_extra444",
        "TF_STORAGE_SECRET": "sec_extra555",
        "TF_SOMETHING_ELSE": "plain_value666",
        "OTHER_TOKEN": "other_value777",
    }
    r = Redactor.from_spec(make_spec(), environ=environ)
    line = " ".join(environ.values())
    assert r(line) == "*** *** *** *** *** *** plain_value666 other_value777"
