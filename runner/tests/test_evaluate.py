import json
from pathlib import Path

import pytest

from tuneflow_runner.interfaces import PreparedData, RunContext, RunnerError
from tuneflow_runner.jobspec import JobSpec
from tuneflow_runner.stages.evaluate import evaluate

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "packages/jobspec/examples/qlora-sft.json"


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

    def __init__(self, result=None):
        self.result = {"eval_loss": 1.25} if result is None else result
        self.calls = 0

    def evaluate(self, ctx):
        self.calls += 1
        return dict(self.result)


def make_ctx(tmp_path, n_eval=4, engine=None) -> RunContext:
    spec = JobSpec.model_validate(json.loads(EXAMPLE.read_text()))
    ctx = RunContext(spec=spec, workdir=tmp_path, reporter=FakeReporter())
    eval_path = tmp_path / "eval.jsonl" if n_eval else None
    ctx.dataset = PreparedData("chat", tmp_path / "train.jsonl", eval_path, 10, n_eval)
    ctx.engine = engine or FakeEngine()
    return ctx


def test_evaluate_records_eval_loss_and_emits_metric(tmp_path):
    ctx = make_ctx(tmp_path)
    ctx.metrics["global_step"] = 20

    evaluate(ctx)

    assert ctx.metrics["eval_loss"] == 1.25
    assert ("metric", 20, {"eval_loss": 1.25}) in ctx.reporter.events


def test_evaluate_passes_extra_engine_metrics(tmp_path):
    ctx = make_ctx(tmp_path, engine=FakeEngine({"eval_loss": 0.5, "eval_runtime": 3.0}))
    evaluate(ctx)
    assert ctx.metrics == {"eval_loss": 0.5, "eval_runtime": 3.0}
    assert ("metric", 0, {"eval_loss": 0.5, "eval_runtime": 3.0}) in ctx.reporter.events


def test_evaluate_skips_without_eval_split(tmp_path):
    ctx = make_ctx(tmp_path, n_eval=0)
    evaluate(ctx)
    assert ctx.engine.calls == 0
    assert "eval_loss" not in ctx.metrics
    assert not [e for e in ctx.reporter.events if e[0] == "metric"]


def test_evaluate_needs_a_trained_model(tmp_path):
    ctx = make_ctx(tmp_path)
    ctx.engine = None
    with pytest.raises(RunnerError) as err:
        evaluate(ctx)
    assert err.value.code == "unknown"


def test_evaluate_requires_eval_loss_from_engine(tmp_path):
    ctx = make_ctx(tmp_path, engine=FakeEngine({"accuracy": 0.9}))
    with pytest.raises(RunnerError) as err:
        evaluate(ctx)
    assert err.value.code == "unknown"
    assert "eval_loss" in err.value.detail
