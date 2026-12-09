"""Tests for M7 objectives (ORPO, KTO, SimPO, CPT, GRPO) and DoRA without a GPU."""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from tuneflow_runner.engines import mapping, trl_engine, unsloth_engine
from tuneflow_runner.engines.trl_engine import TrlEngine
from tuneflow_runner.engines.unsloth_engine import UnslothEngine
from tuneflow_runner.interfaces import PreparedData, RunContext, RunnerError
from tuneflow_runner.jobspec import JobSpec
from tuneflow_runner.stages.prepare_data import prepare_data
from tuneflow_runner.stages.train import load_and_train

FIXTURES = Path(__file__).parent / "fixtures/train"


def make_spec(**changes) -> JobSpec:
    data = json.loads((FIXTURES / "spec.json").read_text())
    for dotted, value in changes.items():
        target = data
        *path, last = dotted.split("__")
        for key in path:
            target = target[key]
        target[last] = value
    return JobSpec.model_validate(data)


class RecordingReporter:
    def __init__(self):
        self.logs: list[tuple[str, str]] = []

    def status(self, status, message=""):
        pass

    def log(self, line, level="info"):
        self.logs.append((level, line))

    def metric(self, step, **values):
        pass

    def artifact(self, kind, uri, size_bytes=None, meta=None):
        pass

    def failure(self, code, detail):
        pass


# --- Golden tests: SFT and DPO configs unchanged ----------------------------------------


def test_golden_sft_config_unchanged(tmp_path, monkeypatch):
    from trl import SFTConfig

    monkeypatch.setattr(trl_engine, "cuda_available", lambda: False)
    spec = make_spec(method__objective="sft", data__format="chat")
    args = trl_engine.trainer_args(spec, tmp_path)

    expected_args = {
        "output_dir": str(tmp_path),
        "num_train_epochs": 1.0,
        "learning_rate": 2e-4,
        "per_device_train_batch_size": 2,
        "per_device_eval_batch_size": 2,
        "gradient_accumulation_steps": 1,
        "lr_scheduler_type": "linear",
        "warmup_steps": 0.1,
        "seed": 42,
        "logging_steps": 1,
        "report_to": "none",
        "save_strategy": "no",
        "eval_strategy": "no",
        "include_num_input_tokens_seen": True,
        "max_length": 256,
        "packing": False,
        "bf16": False,
        "fp16": False,
        "use_cpu": True,
    }
    assert args == expected_args
    cfg = SFTConfig(**args)
    assert cfg.packing is False
    assert cfg.max_length == 256
    assert mapping.lora_config(spec) == {
        "r": 8,
        "lora_alpha": 16,
        "lora_dropout": 0.05,
        "target_modules": "all-linear",
        "use_dora": False,
        "bias": "none",
        "task_type": "CAUSAL_LM",
    }


def test_golden_dpo_config_unchanged(tmp_path, monkeypatch):
    from trl import DPOConfig

    monkeypatch.setattr(trl_engine, "cuda_available", lambda: False)
    spec = make_spec(method__objective="dpo", data__format="preference")
    args = trl_engine.trainer_args(spec, tmp_path)

    baseline = {
        "output_dir": str(tmp_path),
        "num_train_epochs": 1.0,
        "learning_rate": 2e-4,
        "per_device_train_batch_size": 2,
        "per_device_eval_batch_size": 2,
        "gradient_accumulation_steps": 1,
        "lr_scheduler_type": "linear",
        "warmup_steps": 0.1,
        "seed": 42,
        "logging_steps": 1,
        "report_to": "none",
        "save_strategy": "no",
        "eval_strategy": "no",
        "include_num_input_tokens_seen": True,
        "max_length": 256,
        "bf16": False,
        "fp16": False,
        "use_cpu": True,
    }
    assert DPOConfig(**args).to_json_string() == DPOConfig(**baseline).to_json_string()
    assert args["beta"] == pytest.approx(0.1)


# --- Objective -> trainer mapping --------------------------------------------------------


@pytest.mark.parametrize(
    ("objective", "fmt", "trainer_name", "config_name", "expected_extra"),
    [
        ("sft", "chat", "SFTTrainer", "SFTConfig", {"packing": False}),
        ("dpo", "preference", "DPOTrainer", "DPOConfig", {"beta": 0.1}),
        ("orpo", "preference", "ORPOTrainer", "ORPOConfig", {"beta": 0.1}),
        ("kto", "preference", "KTOTrainer", "KTOConfig", {"beta": 0.1}),
        (
            "simpo",
            "preference",
            "CPOTrainer",
            "CPOConfig",
            {"loss_type": "simpo", "cpo_alpha": 0.0, "beta": 0.1},
        ),
        (
            "cpt",
            "text",
            "SFTTrainer",
            "SFTConfig",
            {"packing": True, "dataset_text_field": "text"},
        ),
    ],
)
def test_mapping_selects_trainer_and_extra_args(
    objective, fmt, trainer_name, config_name, expected_extra
):
    spec = make_spec(method__objective=objective, data__format=fmt)
    tm = mapping.trainer_for(spec)
    assert tm.trainer_class == trainer_name
    assert tm.config_class == config_name
    assert tm.extra_args == expected_extra


@pytest.mark.parametrize(
    ("objective", "fmt"),
    [
        ("sft", "chat"),
        ("dpo", "preference"),
        ("orpo", "preference"),
        ("kto", "preference"),
        ("simpo", "preference"),
        ("cpt", "text"),
    ],
)
def test_build_trainer_instantiates_mapped_fake_trainer(tmp_path, monkeypatch, objective, fmt):
    monkeypatch.setattr(trl_engine, "cuda_available", lambda: False)
    spec = make_spec(method__objective=objective, data__format=fmt)
    tm = mapping.trainer_for(spec)

    captured = {}

    class FakeConfig:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class FakeTrainer:
        def __init__(self, **kwargs):
            captured["trainer_cls"] = tm.trainer_class
            captured["config_cls"] = tm.config_class
            captured["kwargs"] = kwargs

    monkeypatch.setattr(mapping, "resolve_trainer_classes", lambda _tm: (FakeTrainer, FakeConfig))

    args = trl_engine.trainer_args(spec, tmp_path)
    trainer = trl_engine.build_trainer(
        objective,
        model="fake-model",
        tokenizer="fake-tok",
        train_ds="fake-train",
        eval_ds="fake-eval",
        args=args,
        callbacks=[],
    )
    assert isinstance(trainer, FakeTrainer)
    assert captured["trainer_cls"] == tm.trainer_class
    assert captured["config_cls"] == tm.config_class
    cfg_kwargs = captured["kwargs"]["args"].kwargs
    for key, val in tm.extra_args.items():
        assert cfg_kwargs[key] == val


def test_real_trl_configs_construct_for_all_supported_objectives(tmp_path, monkeypatch):
    monkeypatch.setattr(trl_engine, "cuda_available", lambda: False)
    cases = [
        ("sft", "chat"),
        ("dpo", "preference"),
        ("orpo", "preference"),
        ("kto", "preference"),
        ("simpo", "preference"),
        ("cpt", "text"),
    ]
    for objective, fmt in cases:
        spec = make_spec(method__objective=objective, data__format=fmt)
        tm = mapping.trainer_for(spec)
        trainer_cls, config_cls = mapping.resolve_trainer_classes(tm)
        assert trainer_cls.__name__ == tm.trainer_class
        assert config_cls.__name__ == tm.config_class
        cfg = config_cls(**trl_engine.trainer_args(spec, tmp_path))
        if objective == "simpo":
            assert cfg.loss_type == "simpo"
            assert cfg.cpo_alpha == 0
            assert cfg.beta == pytest.approx(0.1)
        elif objective == "cpt":
            assert cfg.packing is True
            assert cfg.dataset_text_field == "text"
        elif objective in ("dpo", "orpo", "kto"):
            assert cfg.beta == pytest.approx(0.1)


def test_cpt_requires_text_data_format():
    engine = TrlEngine()
    assert engine.supports(make_spec(method__objective="cpt", data__format="text")) is None
    reason = engine.supports(make_spec(method__objective="cpt", data__format="chat"))
    assert reason and "text" in reason


def test_simpo_and_orpo_require_preference_data():
    engine = TrlEngine()
    for obj in ("simpo", "orpo", "kto"):
        assert engine.supports(make_spec(method__objective=obj, data__format="preference")) is None
        reason = engine.supports(make_spec(method__objective=obj, data__format="chat"))
        assert reason and "preference" in reason


# --- KTO data conversion -----------------------------------------------------------------


def test_kto_splits_preference_pairs_into_true_and_false(tmp_path):
    src = tmp_path / "pairs.jsonl"
    src.write_text(
        json.dumps({"prompt": "Hi", "chosen": "Hello!", "rejected": "Go away."}) + "\n"
        + json.dumps({"prompt": "2+2?", "chosen": "4", "rejected": "5"}) + "\n",
        encoding="utf-8",
    )
    data = PreparedData(format="preference", train_path=src, eval_path=None, n_train=2, n_eval=0)
    train_ds, eval_ds = trl_engine.load_datasets(data, "kto")
    assert eval_ds is None
    assert train_ds.to_list() == [
        {"prompt": "Hi", "completion": "Hello!", "label": True},
        {"prompt": "Hi", "completion": "Go away.", "label": False},
        {"prompt": "2+2?", "completion": "4", "label": True},
        {"prompt": "2+2?", "completion": "5", "label": False},
    ]


def test_kto_accepts_native_prompt_completion_label_rows(tmp_path):
    src = tmp_path / "kto.jsonl"
    rows = [
        {"prompt": "Hi", "completion": "Hello!", "label": True},
        {"prompt": "Hi", "completion": "Ugh", "label": False},
    ]
    src.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    spec = make_spec(
        method__objective="kto",
        data__format="preference",
        data__url=src.as_uri(),
        data__eval_split=0.0,
    )
    ctx = RunContext(spec=spec, workdir=tmp_path / "work", reporter=RecordingReporter())
    prepare_data(ctx)
    assert ctx.dataset is not None
    train_ds, _ = trl_engine.load_datasets(ctx.dataset, "kto")
    assert train_ds.to_list() == rows


def test_kto_prepare_data_rejects_non_bool_label(tmp_path):
    src = tmp_path / "bad_kto.jsonl"
    src.write_text(
        json.dumps({"prompt": "Hi", "completion": "Hello!", "label": "yes"}) + "\n",
        encoding="utf-8",
    )
    spec = make_spec(
        method__objective="kto",
        data__format="preference",
        data__url=src.as_uri(),
        data__eval_split=0.0,
    )
    ctx = RunContext(spec=spec, workdir=tmp_path / "work", reporter=RecordingReporter())
    with pytest.raises(RunnerError) as err:
        prepare_data(ctx)
    assert err.value.code == "bad_data"
    assert "label" in err.value.detail


# --- DoRA config & 16-bit fallback -------------------------------------------------------


def test_dora_sets_use_dora_and_disables_4bit():
    spec = make_spec(method__type="dora", model__load_in_4bit=True)
    assert mapping.lora_config(spec)["use_dora"] is True
    assert mapping.load_in_4bit(spec) is False
    assert mapping.dora_fell_back_from_4bit(spec) is True

    spec_16 = make_spec(method__type="dora", model__load_in_4bit=False)
    assert mapping.load_in_4bit(spec_16) is False
    assert mapping.dora_fell_back_from_4bit(spec_16) is False


def test_trl_dora_with_4bit_falls_back_to_16bit_with_log(tmp_path, monkeypatch):
    spec = make_spec(method__type="dora", model__load_in_4bit=True)
    reporter = RecordingReporter()
    data = PreparedData("chat", FIXTURES / "chat.jsonl", None, 1, 0)
    ctx = RunContext(spec=spec, workdir=tmp_path, reporter=reporter, dataset=data)

    loaded_specs = []
    fake_model = MagicMock(name="model")
    fake_tok = MagicMock(name="tokenizer")

    def fake_load_base(s):
        loaded_specs.append(mapping.load_in_4bit(s))
        return fake_model, fake_tok

    captured_lora = {}

    def fake_get_peft_model(model, cfg):
        captured_lora["use_dora"] = cfg.use_dora
        return model

    fake_trainer = MagicMock(name="trainer")
    fake_trainer.model = fake_model

    monkeypatch.setattr(trl_engine, "cuda_available", lambda: False)
    monkeypatch.setattr(trl_engine, "load_base", fake_load_base)
    monkeypatch.setattr(trl_engine, "build_trainer", lambda *a, **kw: fake_trainer)
    monkeypatch.setattr("peft.get_peft_model", fake_get_peft_model)

    assert TrlEngine().supports(spec) is None
    TrlEngine().train(ctx)

    assert loaded_specs == [False]
    assert captured_lora["use_dora"] is True
    assert any("16-bit" in line and "DoRA" in line for _, line in reporter.logs)


def test_unsloth_dora_with_4bit_falls_back_to_16bit_with_log(tmp_path, monkeypatch):
    module = types.ModuleType("unsloth")
    model = MagicMock(name="model")
    tokenizer = MagicMock(name="tokenizer")
    module.FastLanguageModel = MagicMock(name="FastLanguageModel")
    module.FastLanguageModel.from_pretrained.return_value = (model, tokenizer)
    module.FastLanguageModel.get_peft_model.return_value = model
    module.PatchDPOTrainer = MagicMock(name="PatchDPOTrainer")
    monkeypatch.setitem(sys.modules, "unsloth", module)

    fake_trainer = MagicMock(name="trainer")
    monkeypatch.setattr(unsloth_engine, "build_trainer", lambda *a, **kw: fake_trainer)
    monkeypatch.setattr(unsloth_engine, "cuda_available", lambda: True)
    monkeypatch.setattr(unsloth_engine, "unsloth_installed", lambda: True)

    spec = make_spec(engine="unsloth", method__type="dora", model__load_in_4bit=True)
    reporter = RecordingReporter()
    data = PreparedData("chat", FIXTURES / "chat.jsonl", None, 1, 0)
    ctx = RunContext(spec=spec, workdir=tmp_path, reporter=reporter, dataset=data)

    assert UnslothEngine().supports(spec) is None
    UnslothEngine().train(ctx)

    assert module.FastLanguageModel.from_pretrained.call_args.kwargs["load_in_4bit"] is False
    assert module.FastLanguageModel.get_peft_model.call_args.kwargs["use_dora"] is True
    assert any("16-bit" in line and "DoRA" in line for _, line in reporter.logs)


# --- GRPO refusal at validation time -----------------------------------------------------


def test_grpo_refused_in_mapping_before_any_gpu_work():
    spec = make_spec(method__objective="grpo")
    with pytest.raises(RunnerError) as err:
        mapping.trainer_for(spec)
    assert err.value.code == "unsupported_config"
    assert "reward" in err.value.detail.lower()


@pytest.mark.parametrize("engine_name", ["trl", "unsloth"])
def test_grpo_refused_by_load_and_train_before_gpu_work(tmp_path, monkeypatch, engine_name):
    def boom(*args, **kwargs):
        raise AssertionError("must not touch GPU or load model for GRPO")

    monkeypatch.setattr(trl_engine, "load_base", boom)
    monkeypatch.setattr(trl_engine, "cuda_available", lambda: False)
    monkeypatch.setattr(unsloth_engine, "cuda_available", lambda: False)

    spec = make_spec(engine=engine_name, method__objective="grpo")
    data = PreparedData("chat", FIXTURES / "chat.jsonl", None, 1, 0)
    ctx = RunContext(spec=spec, workdir=tmp_path, reporter=RecordingReporter(), dataset=data)

    with pytest.raises(RunnerError) as err:
        load_and_train(ctx)
    assert err.value.code == "unsupported_config"
    assert "reward" in err.value.detail.lower()


def test_preference_beta_defaults_to_0_1_and_respects_override():
    for obj in ("dpo", "orpo", "kto", "simpo"):
        tm_default = mapping.trainer_for_objective(obj)
        assert tm_default.extra_args["beta"] == pytest.approx(0.1)
        tm_custom = mapping.trainer_for_objective(obj, preference_beta=0.25)
        assert tm_custom.extra_args["beta"] == pytest.approx(0.25)


def test_dora_without_4bit_does_not_log_fallback(tmp_path, monkeypatch):
    spec = make_spec(method__type="dora", model__load_in_4bit=False)
    reporter = RecordingReporter()
    data = PreparedData("chat", FIXTURES / "chat.jsonl", None, 1, 0)
    ctx = RunContext(spec=spec, workdir=tmp_path, reporter=reporter, dataset=data)

    fake_model = MagicMock(name="model")
    fake_trainer = MagicMock(name="trainer")
    fake_trainer.model = fake_model

    monkeypatch.setattr(trl_engine, "cuda_available", lambda: False)
    monkeypatch.setattr(trl_engine, "load_base", lambda _s: (fake_model, MagicMock()))
    monkeypatch.setattr(trl_engine, "build_trainer", lambda *a, **kw: fake_trainer)
    monkeypatch.setattr("peft.get_peft_model", lambda model, cfg: model)

    TrlEngine().train(ctx)
    assert not any("falling back" in line.lower() for _, line in reporter.logs)


def test_unsloth_cpt_trains_packed_text_without_dpo_patch(tmp_path, monkeypatch):
    module = types.ModuleType("unsloth")
    model = MagicMock(name="model")
    tokenizer = MagicMock(name="tokenizer")
    module.FastLanguageModel = MagicMock(name="FastLanguageModel")
    module.FastLanguageModel.from_pretrained.return_value = (model, tokenizer)
    module.FastLanguageModel.get_peft_model.return_value = model
    module.PatchDPOTrainer = MagicMock(name="PatchDPOTrainer")
    monkeypatch.setitem(sys.modules, "unsloth", module)

    captured = {}

    def fake_build(objective, model, tokenizer, train_ds, eval_ds, args, callbacks):
        captured["objective"] = objective
        captured["args"] = args
        captured["rows"] = train_ds.to_list()
        return MagicMock(name="trainer")

    monkeypatch.setattr(unsloth_engine, "build_trainer", fake_build)
    monkeypatch.setattr(trl_engine, "cuda_available", lambda: False)

    text_file = tmp_path / "corpus.jsonl"
    text_file.write_text(json.dumps({"text": "Domain knowledge paragraph."}) + "\n", encoding="utf-8")
    spec = make_spec(engine="unsloth", method__objective="cpt", data__format="text")
    data = PreparedData("text", text_file, None, 1, 0)
    ctx = RunContext(spec=spec, workdir=tmp_path, reporter=RecordingReporter(), dataset=data)

    UnslothEngine().train(ctx)
    module.PatchDPOTrainer.assert_not_called()
    assert captured["objective"] == "cpt"
    assert captured["args"]["packing"] is True
    assert captured["args"]["dataset_text_field"] == "text"
    assert captured["rows"] == [{"text": "Domain knowledge paragraph."}]

