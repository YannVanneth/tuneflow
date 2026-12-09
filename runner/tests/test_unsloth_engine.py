"""The Unsloth engine with a fake `unsloth` module: Unsloth needs CUDA, so it is not installed here."""

import json
import subprocess
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from tuneflow_runner.engines import unsloth_engine
from tuneflow_runner.engines.unsloth_engine import UnslothEngine
from tuneflow_runner.interfaces import PreparedData, RunContext
from tuneflow_runner.jobspec import JobSpec

FIXTURES = Path(__file__).parent / "fixtures/train"


def make_spec(**changes) -> JobSpec:
    data = json.loads((FIXTURES / "spec.json").read_text())
    data["engine"] = "unsloth"
    for dotted, value in changes.items():
        target = data
        *path, last = dotted.split("__")
        for key in path:
            target = target[key]
        target[last] = value
    return JobSpec.model_validate(data)


class Reporter:
    def status(self, status, message=""):
        pass

    def log(self, line, level="info"):
        pass

    def metric(self, step, **values):
        pass

    def artifact(self, kind, uri, size_bytes=None, meta=None):
        pass

    def failure(self, code, detail):
        pass


class FakeTrainer:
    def __init__(self):
        self.trained = False

    def train(self):
        self.trained = True


@pytest.fixture
def fake_unsloth(monkeypatch):
    module = types.ModuleType("unsloth")
    model = MagicMock(name="model")
    tokenizer = MagicMock(name="tokenizer")
    module.FastLanguageModel = MagicMock(name="FastLanguageModel")
    module.FastLanguageModel.from_pretrained.return_value = (model, tokenizer)
    module.FastLanguageModel.get_peft_model.return_value = model
    module.PatchDPOTrainer = MagicMock(name="PatchDPOTrainer")
    monkeypatch.setitem(sys.modules, "unsloth", module)
    module.model, module.tokenizer = model, tokenizer
    return module


@pytest.fixture
def built(monkeypatch):
    calls = []

    def fake_build_trainer(objective, model, tokenizer, train_ds, eval_ds, args, callbacks):
        trainer = FakeTrainer()
        calls.append({"objective": objective, "model": model, "args": args, "trainer": trainer,
                      "train_ds": train_ds, "callbacks": callbacks})
        return trainer

    monkeypatch.setattr(unsloth_engine, "build_trainer", fake_build_trainer)
    return calls


def _ctx(tmp_path, spec, train_file="chat.jsonl", fmt="chat"):
    data = PreparedData(fmt, FIXTURES / train_file, None, 1, 0)
    return RunContext(spec=spec, workdir=tmp_path, reporter=Reporter(), dataset=data)


def test_importing_the_engine_does_not_import_unsloth():
    code = "import sys, tuneflow_runner.engines.unsloth_engine; assert 'unsloth' not in sys.modules"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def test_unsloth_calls_from_pretrained_with_spec_values(tmp_path, fake_unsloth, built):
    spec = make_spec(model__max_seq_len=1024, model__load_in_4bit=True, method__type="qlora")
    ctx = _ctx(tmp_path, spec)
    UnslothEngine().train(ctx)

    flm = fake_unsloth.FastLanguageModel
    kwargs = flm.from_pretrained.call_args.kwargs
    assert kwargs["model_name"] == "HuggingFaceTB/SmolLM2-135M-Instruct"
    assert kwargs["max_seq_length"] == 1024
    assert kwargs["load_in_4bit"] is True

    peft = flm.get_peft_model.call_args.kwargs
    assert peft["r"] == 8
    assert peft["lora_alpha"] == 16
    assert peft["lora_dropout"] == 0.05
    assert peft["use_gradient_checkpointing"] == "unsloth"
    assert "q_proj" in peft["target_modules"] and "down_proj" in peft["target_modules"]

    assert built[0]["objective"] == "sft"
    assert built[0]["trainer"].trained
    assert len(built[0]["train_ds"]) == 16
    fake_unsloth.PatchDPOTrainer.assert_not_called()

    assert ctx.adapter_dir == tmp_path / "adapter"
    fake_unsloth.model.save_pretrained.assert_called_once_with(str(tmp_path / "adapter"))
    fake_unsloth.tokenizer.save_pretrained.assert_called_once_with(str(tmp_path / "adapter"))
    assert ctx.model_handle.model is fake_unsloth.model


def test_unsloth_named_target_modules_pass_through(tmp_path, fake_unsloth, built):
    spec = make_spec(method__lora={"r": 4, "alpha": 4, "target_modules": ["q_proj", "v_proj"]})
    UnslothEngine().train(_ctx(tmp_path, spec))
    peft = fake_unsloth.FastLanguageModel.get_peft_model.call_args.kwargs
    assert peft["target_modules"] == ["q_proj", "v_proj"]


@pytest.mark.parametrize("objective", ["dpo", "orpo", "kto", "simpo"])
def test_unsloth_dpo_patches_trainer(tmp_path, fake_unsloth, built, objective):
    spec = make_spec(method__objective=objective, data__format="preference")
    UnslothEngine().train(_ctx(tmp_path, spec, "preference.jsonl", "preference"))
    fake_unsloth.PatchDPOTrainer.assert_called_once()
    assert built[0]["objective"] == objective


def test_unsloth_supports_m7_objectives_and_refuses_grpo_and_full(monkeypatch):
    monkeypatch.setattr(unsloth_engine, "cuda_available", lambda: True)
    monkeypatch.setattr(unsloth_engine, "unsloth_installed", lambda: True)
    engine = UnslothEngine()
    assert engine.supports(make_spec()) is None
    assert engine.supports(make_spec(method__objective="dpo", data__format="preference")) is None
    assert engine.supports(make_spec(method__objective="orpo", data__format="preference")) is None
    assert engine.supports(make_spec(method__objective="kto", data__format="preference")) is None
    assert engine.supports(make_spec(method__objective="simpo", data__format="preference")) is None
    assert engine.supports(make_spec(method__objective="cpt", data__format="text")) is None
    assert engine.supports(make_spec(method__type="dora")) is None
    grpo_reason = engine.supports(make_spec(method__objective="grpo"))
    assert grpo_reason and "reward" in grpo_reason.lower()
    assert engine.supports(make_spec(method__type="full", method__lora=None))


def test_unsloth_merge_saves_merged_16bit(tmp_path, fake_unsloth, built):
    ctx = _ctx(tmp_path, make_spec())
    engine = UnslothEngine()
    engine.train(ctx)
    out = engine.merge(ctx, tmp_path / "merged")
    assert out == tmp_path / "merged"
    fake_unsloth.model.save_pretrained_merged.assert_called_once_with(
        str(tmp_path / "merged"), fake_unsloth.tokenizer, save_method="merged_16bit"
    )
