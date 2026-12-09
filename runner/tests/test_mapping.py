import json
from pathlib import Path

import pytest

from tuneflow_runner.engines import mapping
from tuneflow_runner.engines.callbacks import MetricsCallback
from tuneflow_runner.jobspec import JobSpec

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


def test_qlora_sets_4bit_and_lora():
    spec = make_spec(method__type="qlora")
    assert mapping.load_in_4bit(spec) is True
    lora = mapping.lora_config(spec)
    assert lora["r"] == 8
    assert lora["lora_alpha"] == 16
    assert lora["lora_dropout"] == 0.05
    assert lora["task_type"] == "CAUSAL_LM"


def test_load_in_4bit_follows_model_flag_for_lora():
    assert mapping.load_in_4bit(make_spec()) is False
    assert mapping.load_in_4bit(make_spec(model__load_in_4bit=True)) is True


def test_all_linear_passthrough():
    lora = mapping.lora_config(make_spec())
    assert lora["target_modules"] == "all-linear"


def test_named_target_modules_stay_a_list():
    spec = make_spec(method__lora={"r": 4, "alpha": 8, "target_modules": ["q_proj", "v_proj"]})
    assert mapping.lora_config(spec)["target_modules"] == ["q_proj", "v_proj"]


def test_dora_turns_on_use_dora():
    assert mapping.lora_config(make_spec(method__type="dora"))["use_dora"] is True
    assert mapping.lora_config(make_spec())["use_dora"] is False


def test_full_finetune_has_no_lora_config():
    assert mapping.lora_config(make_spec(method__type="full", method__lora=None)) is None


def test_epochs_lr_scheduler_mapped(tmp_path):
    spec = make_spec(
        train__epochs=2.5, train__lr=1e-4, train__scheduler="cosine", train__warmup_ratio=0.05,
        train__batch_size=4, train__grad_accum=8, train__seed=7,
    )
    args = mapping.training_args(spec, tmp_path)
    assert args["output_dir"] == str(tmp_path)
    assert args["num_train_epochs"] == 2.5
    assert args["learning_rate"] == 1e-4
    assert args["lr_scheduler_type"] == "cosine"
    assert args["warmup_steps"] == 0.05  # a value below 1 is a ratio of total steps
    assert args["per_device_train_batch_size"] == 4
    assert args["gradient_accumulation_steps"] == 8
    assert args["seed"] == 7
    assert args["report_to"] == "none"
    assert "max_steps" not in args


def test_save_every_steps_none_means_no_intermediate_saves(tmp_path):
    args = mapping.training_args(make_spec(), tmp_path)
    assert args["save_strategy"] == "no"
    assert "save_steps" not in args


def test_save_every_steps_sets_step_checkpoints(tmp_path):
    args = mapping.training_args(make_spec(train__save_every_steps=50), tmp_path)
    assert args["save_strategy"] == "steps"
    assert args["save_steps"] == 50


def test_smoke_max_steps_override(tmp_path, monkeypatch):
    monkeypatch.setenv("TF_SMOKE_MAX_STEPS", "5")
    assert mapping.training_args(make_spec(), tmp_path)["max_steps"] == 5


class _State:
    def __init__(self, step, max_steps, tokens=0):
        self.global_step = step
        self.max_steps = max_steps
        self.num_input_tokens_seen = tokens


class _Reporter:
    def __init__(self):
        self.metrics = []

    def metric(self, step, **values):
        self.metrics.append((step, values))


def test_metrics_callback_reports_loss_lr_epoch_and_progress():
    reporter = _Reporter()
    cb = MetricsCallback(reporter, total_steps=10)
    cb.on_log(None, _State(5, 10), None, logs={"loss": 1.5, "learning_rate": 2e-4, "epoch": 0.5})
    step, values = reporter.metrics[-1]
    assert step == 5
    assert values["loss"] == 1.5
    assert values["lr"] == 2e-4
    assert values["epoch"] == 0.5
    assert values["progress"] == 0.5


def test_metrics_callback_reports_tokens_per_sec(monkeypatch):
    clock = iter([100.0, 102.0])
    monkeypatch.setattr("tuneflow_runner.engines.callbacks.time.monotonic", lambda: next(clock))
    reporter = _Reporter()
    cb = MetricsCallback(reporter, total_steps=None)
    cb.on_train_begin(None, _State(0, 4), None)
    cb.on_log(None, _State(2, 4, tokens=1000), None, logs={"loss": 1.0})
    _, values = reporter.metrics[-1]
    assert values["tokens_per_sec"] == pytest.approx(500.0)
    assert values["progress"] == 0.5


def test_metrics_callback_ignores_logs_without_numbers():
    reporter = _Reporter()
    MetricsCallback(reporter, total_steps=4).on_log(None, _State(1, 4), None, logs={"note": "x"})
    _, values = reporter.metrics[-1]
    assert values == {"progress": 0.25}


def test_step_checkpoints_are_capped_so_the_disk_does_not_fill(tmp_path):
    args = mapping.training_args(make_spec(train__save_every_steps=10), tmp_path)
    assert args["save_total_limit"] == 2
