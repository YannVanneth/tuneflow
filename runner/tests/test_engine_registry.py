import json
from pathlib import Path

import pytest

from tuneflow_runner.engines import get_engine, trl_engine
from tuneflow_runner.interfaces import Engine, PreparedData, RunContext, RunnerError
from tuneflow_runner.jobspec import JobSpec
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


class NullReporter:
    def __init__(self):
        self.logs = []

    def status(self, status, message=""):
        pass

    def log(self, line, level="info"):
        self.logs.append(line)

    def metric(self, step, **values):
        pass

    def artifact(self, kind, uri, size_bytes=None, meta=None):
        pass

    def failure(self, code, detail):
        pass


def test_unknown_engine_is_unsupported_config():
    with pytest.raises(RunnerError) as err:
        get_engine("gremlin")
    assert err.value.code == "unsupported_config"


def test_axolotl_without_gpu_is_unsupported(monkeypatch):
    from tuneflow_runner.engines import axolotl_engine

    monkeypatch.setattr(axolotl_engine, "cuda_available", lambda: False)
    assert get_engine("axolotl").supports(make_spec(engine="axolotl")) == "Axolotl needs a GPU"


@pytest.mark.parametrize("name", ["trl", "unsloth", "axolotl"])
def test_known_engines_satisfy_the_protocol(name):
    engine = get_engine(name)
    assert isinstance(engine, Engine)
    assert engine.name == name


def test_trl_qlora_on_cpu_is_unsupported_with_reason(monkeypatch):
    monkeypatch.setattr(trl_engine, "cuda_available", lambda: False)
    reason = get_engine("trl").supports(make_spec(method__type="qlora"))
    assert reason == "4-bit training needs a GPU"


def test_trl_4bit_model_flag_on_cpu_is_unsupported(monkeypatch):
    monkeypatch.setattr(trl_engine, "cuda_available", lambda: False)
    assert get_engine("trl").supports(make_spec(model__load_in_4bit=True)) == "4-bit training needs a GPU"


def test_trl_lora_sft_on_cpu_is_supported(monkeypatch):
    monkeypatch.setattr(trl_engine, "cuda_available", lambda: False)
    assert get_engine("trl").supports(make_spec()) is None


@pytest.mark.parametrize("objective", ["grpo", "simpo", "cpt"])
def test_trl_later_objectives_are_unsupported(objective):
    reason = get_engine("trl").supports(make_spec(method__objective=objective))
    assert reason and objective in reason


def test_trl_preference_objective_needs_preference_data():
    reason = get_engine("trl").supports(make_spec(method__objective="dpo"))
    assert reason and "preference" in reason


def test_trl_sft_rejects_preference_data():
    reason = get_engine("trl").supports(make_spec(data__format="preference"))
    assert reason and "sft" in reason


def test_unsloth_without_gpu_is_unsupported(monkeypatch):
    from tuneflow_runner.engines import unsloth_engine

    monkeypatch.setattr(unsloth_engine, "cuda_available", lambda: False)
    assert get_engine("unsloth").supports(make_spec(engine="unsloth")) == "Unsloth needs a GPU"


class FakeEngine:
    name = "fake"

    def __init__(self, reason=None):
        self.reason = reason
        self.trained = False

    def supports(self, spec):
        return self.reason

    def train(self, ctx):
        self.trained = True
        ctx.adapter_dir = ctx.workdir / "adapter"
        ctx.model_handle = "handle"

    def generate(self, ctx, prompts, use_adapter, max_new_tokens=256):
        return []

    def evaluate(self, ctx):
        return {}

    def merge(self, ctx, out_dir):
        return out_dir


def _ctx(tmp_path, spec=None):
    data = PreparedData("chat", FIXTURES / "chat.jsonl", None, 16, 0)
    return RunContext(spec=spec or make_spec(), workdir=tmp_path, reporter=NullReporter(), dataset=data)


def test_load_and_train_sets_engine_adapter_and_handle(tmp_path, monkeypatch):
    fake = FakeEngine()
    monkeypatch.setattr("tuneflow_runner.stages.train.get_engine", lambda name: fake)
    ctx = _ctx(tmp_path)
    load_and_train(ctx)
    assert fake.trained
    assert ctx.engine is fake
    assert ctx.adapter_dir == tmp_path / "adapter"
    assert ctx.model_handle == "handle"


def test_load_and_train_refuses_unsupported_spec_before_training(tmp_path, monkeypatch):
    fake = FakeEngine(reason="4-bit training needs a GPU")
    monkeypatch.setattr("tuneflow_runner.stages.train.get_engine", lambda name: fake)
    with pytest.raises(RunnerError) as err:
        load_and_train(_ctx(tmp_path))
    assert err.value.code == "unsupported_config"
    assert "4-bit training needs a GPU" in err.value.detail
    assert not fake.trained


def test_load_and_train_needs_prepared_data(tmp_path):
    ctx = _ctx(tmp_path)
    ctx.dataset = None
    with pytest.raises(RunnerError) as err:
        load_and_train(ctx)
    assert err.value.code == "bad_data"


def test_load_and_train_fails_if_engine_leaves_no_adapter(tmp_path, monkeypatch):
    class Lazy(FakeEngine):
        def train(self, ctx):
            pass

    monkeypatch.setattr("tuneflow_runner.stages.train.get_engine", lambda name: Lazy())
    with pytest.raises(RunnerError) as err:
        load_and_train(_ctx(tmp_path))
    assert err.value.code == "unknown"


def test_model_load_errors_map_to_failure_codes():
    import httpx
    from huggingface_hub.errors import GatedRepoError, RepositoryNotFoundError

    resp = httpx.Response(401, request=httpx.Request("GET", "https://huggingface.co/x"))
    assert trl_engine.model_load_error(GatedRepoError("gated", response=resp)).code == (
        "model_access_denied"
    )
    assert trl_engine.model_load_error(RepositoryNotFoundError("nope", response=resp)).code == (
        "model_not_found"
    )
    assert trl_engine.model_load_error(OSError("connection reset")).code == "download_failed"
    not_an_id = OSError("x/y is not a local folder and is not a valid model identifier")
    assert trl_engine.model_load_error(not_an_id).code == "model_not_found"


def test_trl_trainer_args_on_cpu_turn_off_mixed_precision(tmp_path, monkeypatch):
    # TRL configs default to bf16=True, which refuses to start on a CPU.
    monkeypatch.setattr(trl_engine, "cuda_available", lambda: False)
    args = trl_engine.trainer_args(make_spec(), tmp_path)
    assert args["bf16"] is False and args["fp16"] is False
    assert args["use_cpu"] is True
    assert args["max_length"] == 256
    assert args["packing"] is False


def test_trl_sft_config_builds_on_cpu(tmp_path, monkeypatch):
    from trl import SFTConfig

    monkeypatch.setattr(trl_engine, "cuda_available", lambda: False)
    config = SFTConfig(**trl_engine.trainer_args(make_spec(), tmp_path))
    assert config.bf16 is False
