"""Real training on CPU with SmolLM2-135M-Instruct. Opt-in: uv run pytest -m slow"""

import json
from pathlib import Path

import pytest

from tuneflow_runner.interfaces import PreparedData, RunContext
from tuneflow_runner.jobspec import JobSpec
from tuneflow_runner.stages.train import load_and_train

pytestmark = pytest.mark.slow

FIXTURES = Path(__file__).parent / "fixtures/train"


class RecordingReporter:
    def __init__(self):
        self.metrics: list[tuple[int, dict]] = []
        self.logs: list[str] = []

    def status(self, status, message=""):
        pass

    def log(self, line, level="info"):
        self.logs.append(line)

    def metric(self, step, **values):
        self.metrics.append((step, values))

    def artifact(self, kind, uri, size_bytes=None, meta=None):
        pass

    def failure(self, code, detail):
        pass


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    mp = pytest.MonkeyPatch()
    mp.setenv("TF_SMOKE_MAX_STEPS", "5")
    try:
        spec = JobSpec.model_validate_json((FIXTURES / "spec.json").read_text())
        data = PreparedData(
            format="chat",
            train_path=FIXTURES / "chat.jsonl",
            eval_path=FIXTURES / "chat_eval.jsonl",
            n_train=sum(1 for _ in (FIXTURES / "chat.jsonl").open()),
            n_eval=sum(1 for _ in (FIXTURES / "chat_eval.jsonl").open()),
        )
        reporter = RecordingReporter()
        ctx = RunContext(
            spec=spec, workdir=tmp_path_factory.mktemp("run"), reporter=reporter, dataset=data
        )
        load_and_train(ctx)
        yield ctx, reporter
    finally:
        mp.undo()


def test_trl_sft_tiny_model_trains_and_emits_metrics(trained):
    ctx, reporter = trained
    assert ctx.engine is not None and ctx.engine.name == "trl"
    assert ctx.model_handle is not None
    assert (ctx.adapter_dir / "adapter_config.json").exists()
    assert json.loads((ctx.adapter_dir / "adapter_config.json").read_text())["r"] == 8
    losses = [values for _, values in reporter.metrics if "loss" in values]
    assert losses, reporter.metrics
    assert max(step for step, _ in reporter.metrics) == 5
    assert reporter.metrics[-1][1]["progress"] == pytest.approx(1.0)


def test_generate_with_and_without_adapter_runs(trained):
    ctx, _ = trained
    prompts = ["What is 2 plus 2?", "Name a colour."]
    before = ctx.engine.generate(ctx, prompts, use_adapter=False, max_new_tokens=8)
    after = ctx.engine.generate(ctx, prompts, use_adapter=True, max_new_tokens=8)
    assert len(before) == len(after) == 2
    assert all(isinstance(text, str) and text for text in before + after)
    # Greedy decoding is deterministic: the same call gives the same answer.
    assert ctx.engine.generate(ctx, prompts[:1], use_adapter=False, max_new_tokens=8) == before[:1]


def test_evaluate_returns_eval_loss(trained):
    ctx, _ = trained
    metrics = ctx.engine.evaluate(ctx)
    assert metrics["eval_loss"] > 0


def test_merge_writes_fp16_model(trained, tmp_path):
    ctx, _ = trained
    out = ctx.engine.merge(ctx, tmp_path / "merged")
    config = json.loads((out / "config.json").read_text())
    assert config.get("dtype", config.get("torch_dtype")) == "float16"
    assert list(out.glob("*.safetensors"))
    assert (out / "tokenizer_config.json").exists()
    assert not (out / "adapter_config.json").exists()
