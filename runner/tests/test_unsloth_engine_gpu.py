"""Real Unsloth training on a CUDA GPU. Skipped unless CUDA and unsloth are present."""

import importlib.util
import json
from pathlib import Path

import pytest

pytestmark = pytest.mark.gpu

FIXTURES = Path(__file__).parent / "fixtures/train"


def _gpu_ready() -> bool:
    if importlib.util.find_spec("unsloth") is None:
        return False
    import torch

    return torch.cuda.is_available()


class Reporter:
    def __init__(self):
        self.metrics = []

    def status(self, status, message=""):
        pass

    def log(self, line, level="info"):
        pass

    def metric(self, step, **values):
        self.metrics.append((step, values))

    def artifact(self, kind, uri, size_bytes=None, meta=None):
        pass

    def failure(self, code, detail):
        pass


@pytest.mark.skipif(not _gpu_ready(), reason="needs a CUDA GPU and unsloth")
def test_unsloth_qlora_sft_trains_generates_and_merges(tmp_path, monkeypatch):
    from tuneflow_runner.interfaces import PreparedData, RunContext
    from tuneflow_runner.jobspec import JobSpec
    from tuneflow_runner.stages.train import load_and_train

    monkeypatch.setenv("TF_SMOKE_MAX_STEPS", "5")
    data = json.loads((FIXTURES / "spec.json").read_text())
    data["engine"] = "unsloth"
    data["method"]["type"] = "qlora"
    data["model"]["load_in_4bit"] = True
    spec = JobSpec.model_validate(data)
    prepared = PreparedData("chat", FIXTURES / "chat.jsonl", FIXTURES / "chat_eval.jsonl", 16, 4)
    reporter = Reporter()
    ctx = RunContext(spec=spec, workdir=tmp_path, reporter=reporter, dataset=prepared)

    load_and_train(ctx)

    assert (ctx.adapter_dir / "adapter_config.json").exists()
    assert any("loss" in values for _, values in reporter.metrics)
    answers = ctx.engine.generate(ctx, ["What is 2 plus 2?"], use_adapter=True, max_new_tokens=8)
    base = ctx.engine.generate(ctx, ["What is 2 plus 2?"], use_adapter=False, max_new_tokens=8)
    assert answers[0] and base[0]
    assert ctx.engine.evaluate(ctx)["eval_loss"] > 0
    merged = ctx.engine.merge(ctx, tmp_path / "merged")
    assert (merged / "config.json").exists()
