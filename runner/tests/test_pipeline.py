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


# --- C1: a failure after training must not throw the trained model away -----------------

DATA = Path(__file__).parent / "fixtures/data"


def _record(ran, name):
    return lambda ctx: ran.append(name)


def _warnings(reporter):
    return [c[2] for c in reporter.calls if c[0] == "log" and c[1] == "warning"]


class MessageReporter(ListReporter):
    def __init__(self):
        super().__init__()
        self.status_messages: dict[str, str] = {}

    def status(self, status, message=""):
        super().status(status, message)
        self.status_messages[status] = message


@pytest.mark.parametrize("stage", ["evaluate", "compare", "export_gguf"])
def test_best_effort_stage_failure_still_uploads_and_succeeds(stages, tmp_path, stage):
    ran = []
    for name in STAGE_NAMES:
        stages.register_stage(name, _record(ran, name))

    def boom(ctx):
        raise RunnerError("unknown", f"{stage} blew up")

    stages.register_stage(stage, boom)
    ctx = make_ctx(tmp_path, reporter=MessageReporter())

    assert stages.run_pipeline(ctx) == 0
    assert "upload" in ran
    assert ctx.reporter.failures() == []
    assert ctx.reporter.statuses()[-1] == "succeeded"
    assert any(stage in w and "blew up" in w for w in _warnings(ctx.reporter))
    assert stage in ctx.skipped
    assert stage in ctx.reporter.status_messages["succeeded"]


def test_best_effort_warning_is_redacted(stages, tmp_path, monkeypatch):
    import io

    from tuneflow_runner.redact import Redactor
    from tuneflow_runner.reporter import JsonlReporter

    monkeypatch.setenv("TF_HF_TOKEN", "hf_SECRET123")
    spec = make_spec()
    buf = io.StringIO()
    reporter = JsonlReporter(buf, run_id=spec.run_id, redactor=Redactor.from_spec(spec))

    def boom(ctx):
        raise RuntimeError("401 for token hf_SECRET123")

    stages.register_stage("compare", boom)
    assert stages.run_pipeline(make_ctx(tmp_path, spec, reporter)) == 0
    assert "hf_SECRET123" not in buf.getvalue()
    events = [json.loads(line) for line in buf.getvalue().splitlines()]
    assert any(e["kind"] == "log" and e["level"] == "warning" for e in events)


def test_merge_failure_still_uploads_the_adapter(stages, tmp_path):
    ran = []
    dest = tmp_path / "dest"
    spec = make_spec(gguf=["q4_k_m"])
    spec = JobSpec.model_validate(
        {**spec.model_dump(mode="json"), "outputs": [{"type": "local", "path": str(dest)}]}
    )

    def train(ctx):
        adapter = ctx.workdir / "adapter"
        adapter.mkdir()
        (adapter / "adapter_config.json").write_text("{}")
        ctx.adapter_dir = adapter

    def merge(ctx):
        ctx.merged_dir = ctx.workdir / "half-merged"  # set before the failure
        raise RuntimeError("merge exploded")

    stages.register_stage("load_and_train", train)
    stages.register_stage("merge", merge)
    stages.register_stage("export_gguf", _record(ran, "export_gguf"))
    stages.register_stage("upload", pipeline._REAL_STAGES["upload"])
    ctx = make_ctx(tmp_path / "work", spec, MessageReporter())
    ctx.workdir.mkdir()

    assert stages.run_pipeline(ctx) == 0
    assert (dest / spec.run_id / "adapter" / "adapter_config.json").exists()
    assert not (dest / spec.run_id / "half-merged").exists()
    assert ran == []  # GGUF needs the merged model
    assert ctx.skipped == ["merge", "export_gguf"]
    assert ctx.reporter.statuses()[-1] == "succeeded"
    assert any("merge exploded" in w for w in _warnings(ctx.reporter))


def test_cancel_during_a_best_effort_stage_still_cancels(stages, tmp_path):
    def stop(ctx):
        raise KeyboardInterrupt

    stages.register_stage("evaluate", stop)
    ctx = make_ctx(tmp_path)
    assert stages.run_pipeline(ctx) == 1
    assert ctx.reporter.failures()[0][0] == "cancelled"
    assert "upload" not in ctx.reporter.statuses()


def test_bad_compare_file_fails_before_training(stages, tmp_path):
    bad = tmp_path / "questions.jsonl"
    bad.write_text('{"question": "ok?"}\n{"nope": 1}\n')
    data = json.loads(EXAMPLE.read_text())
    data["engine"] = "trl"
    data["data"]["url"] = (DATA / "chat.jsonl").as_uri()
    data["post"]["compare_questions_url"] = bad.as_uri()
    ran = []
    stages.register_stage("prepare_data", pipeline._REAL_STAGES["prepare_data"])
    stages.register_stage("load_and_train", _record(ran, "load_and_train"))
    ctx = make_ctx(tmp_path, JobSpec.model_validate(data))

    assert stages.run_pipeline(ctx) == 2
    [(code, detail)] = ctx.reporter.failures()
    assert code == "bad_data"
    assert "question" in detail
    assert ran == []


def test_good_compare_file_is_read_once_in_prepare_data(stages, tmp_path):
    data = json.loads(EXAMPLE.read_text())
    data["data"]["url"] = (DATA / "chat.jsonl").as_uri()
    data["post"]["compare_questions_url"] = (DATA / "questions.jsonl").as_uri()
    ctx = make_ctx(tmp_path, JobSpec.model_validate(data))
    pipeline._REAL_STAGES["prepare_data"](ctx)
    assert ctx.compare_questions == [
        "What is the capital of Cambodia?",
        "How do I reset my password?",
    ]
