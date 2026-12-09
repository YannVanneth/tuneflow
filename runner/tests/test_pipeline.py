import json
from pathlib import Path

import pytest

from tuneflow_runner import pipeline
from tuneflow_runner.failures import classify
from tuneflow_runner.interfaces import STAGES as STAGE_NAMES
from tuneflow_runner.interfaces import RunContext, RunnerError
from tuneflow_runner.jobspec import JobSpec

EXAMPLE = Path(__file__).resolve().parents[2] / "packages/jobspec/examples/qlora-sft.json"


def make_spec(**post) -> JobSpec:
    data = json.loads(EXAMPLE.read_text())
    data["engine"] = "trl"
    data["post"].update(post)
    return JobSpec.model_validate(data)


class ListReporter:
    """Records every call; stands in for the real reporters."""

    def __init__(self):
        self.calls: list[tuple] = []

    def status(self, status, message=""):
        self.calls.append(("status", status))

    def log(self, line, level="info"):
        self.calls.append(("log", level, line))

    def metric(self, step, **values):
        self.calls.append(("metric", step, values))

    def artifact(self, kind, uri, size_bytes=None, meta=None):
        self.calls.append(("artifact", kind, uri))

    def failure(self, code, detail):
        self.calls.append(("failure", code, detail))

    def statuses(self):
        return [c[1] for c in self.calls if c[0] == "status"]

    def failures(self):
        return [c[1:] for c in self.calls if c[0] == "failure"]


@pytest.fixture
def stages(monkeypatch):
    """Fresh placeholder stages, so tests never leak registrations into each other."""
    monkeypatch.setattr(pipeline, "STAGES", [(n, pipeline._placeholder) for n in STAGE_NAMES])
    return pipeline


def make_ctx(tmp_path, spec=None, reporter=None) -> RunContext:
    return RunContext(
        spec=spec or make_spec(), workdir=tmp_path, reporter=reporter or ListReporter()
    )


def test_placeholders_cover_every_stage_in_order():
    assert [name for name, _ in pipeline.STAGES] == list(STAGE_NAMES)


def test_status_events_follow_stage_order(stages, tmp_path):
    ran = []
    for name in STAGE_NAMES:
        stages.register_stage(name, lambda ctx, n=name: ran.append(n))
    ctx = make_ctx(tmp_path)
    assert stages.run_pipeline(ctx) == 0
    assert ran == list(STAGE_NAMES)
    assert ctx.reporter.statuses() == ["starting", *STAGE_NAMES, "succeeded"]


def test_skips_disabled_stages(stages, tmp_path):
    ran = []
    for name in STAGE_NAMES:
        stages.register_stage(name, lambda ctx, n=name: ran.append(n))
    spec = make_spec(eval=False, compare_questions_url=None, merge=False, gguf=[])
    spec.outputs = []
    ctx = make_ctx(tmp_path, spec)
    assert stages.run_pipeline(ctx) == 0
    assert ran == ["prepare_data", "load_and_train"]
    assert ctx.reporter.statuses() == ["starting", "prepare_data", "load_and_train", "succeeded"]


def test_register_stage_rejects_unknown_name(stages):
    with pytest.raises(ValueError):
        stages.register_stage("make_coffee", lambda ctx: None)


def test_oom_maps_to_out_of_memory(stages, tmp_path):
    def boom(ctx):
        raise RuntimeError("CUDA out of memory. Tried to allocate 2.00 GiB")

    stages.register_stage("load_and_train", boom)
    ctx = make_ctx(tmp_path)
    assert stages.run_pipeline(ctx) == 3
    [(code, detail)] = ctx.reporter.failures()
    assert code == "out_of_memory"
    assert "load_and_train" in detail
    assert ctx.reporter.statuses()[-1] == "failed"


def test_torch_oom_error_class_maps_to_out_of_memory():
    class OutOfMemoryError(RuntimeError):  # same name as torch.cuda.OutOfMemoryError
        pass

    assert classify(OutOfMemoryError("whatever")) == "out_of_memory"


@pytest.mark.parametrize(
    ("exc", "code", "exit_code"),
    [
        (RunnerError("bad_data", "line 3 is not JSON"), "bad_data", 2),
        (RunnerError("unsupported_config", "dpo needs preference data"), "unsupported_config", 2),
        (RunnerError("model_not_found", "no such repo"), "model_not_found", 1),
        (ValueError("surprise"), "unknown", 1),
    ],
)
def test_failure_codes_and_exit_codes(stages, tmp_path, exc, code, exit_code):
    def boom(ctx):
        raise exc

    stages.register_stage("prepare_data", boom)
    ctx = make_ctx(tmp_path)
    assert stages.run_pipeline(ctx) == exit_code
    assert ctx.reporter.failures()[0][0] == code
    # Nothing after the failed stage runs.
    assert "load_and_train" not in ctx.reporter.statuses()


def test_unknown_error_in_upload_is_upload_failed(stages, tmp_path):
    def boom(ctx):
        raise ConnectionError("reset by peer")

    stages.register_stage("upload", boom)
    ctx = make_ctx(tmp_path)
    assert stages.run_pipeline(ctx) == 1
    assert ctx.reporter.failures()[0][0] == "upload_failed"


def test_interrupt_reports_cancelled(stages, tmp_path):
    def boom(ctx):
        raise KeyboardInterrupt

    stages.register_stage("load_and_train", boom)
    ctx = make_ctx(tmp_path)
    assert stages.run_pipeline(ctx) == 1
    assert ctx.reporter.failures()[0][0] == "cancelled"
    assert ctx.reporter.statuses()[-1] == "failed"


def test_classify_follows_exception_cause():
    try:
        try:
            raise RuntimeError("CUDA error: out of memory")
        except RuntimeError as inner:
            raise ValueError("training step failed") from inner
    except ValueError as outer:
        assert classify(outer) == "out_of_memory"


def test_hf_hub_errors_map_by_class_name():
    class GatedRepoError(Exception):
        pass

    class RepositoryNotFoundError(Exception):
        pass

    assert classify(GatedRepoError("401")) == "model_access_denied"
    assert classify(RepositoryNotFoundError("404")) == "model_not_found"


def test_host_memory_error_is_unknown_not_out_of_memory(stages, tmp_path):
    """MemoryError is host RAM, not GPU memory: "use a bigger GPU" would be wrong advice."""

    def boom(ctx):
        raise MemoryError

    stages.register_stage("load_and_train", boom)
    ctx = make_ctx(tmp_path)
    assert stages.run_pipeline(ctx) == 1
    [(code, detail)] = ctx.reporter.failures()
    assert code == "unknown"
    assert "host memory" in detail
    assert classify(MemoryError("out of memory")) == "unknown"
