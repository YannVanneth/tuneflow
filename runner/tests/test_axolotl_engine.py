"""Tests for the Axolotl engine: config builder, log parser, failure mapping, subprocess, hooks.

Axolotl itself is not installed in the test environment; subprocess execution is exercised with
tiny fake Python scripts, and post-training hooks mock transformers/peft.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import yaml

from tuneflow_runner.engines import axolotl_engine
from tuneflow_runner.engines.axolotl_engine import (
    AxolotlEngine,
    AxolotlLogParser,
    build_command,
    build_config,
    classify_failure,
)
from tuneflow_runner.interfaces import PreparedData, RunContext, RunnerError
from tuneflow_runner.jobspec import JobSpec

FIXTURES = Path(__file__).parent / "fixtures/train"


def make_spec(**changes) -> JobSpec:
    data = json.loads((FIXTURES / "spec.json").read_text())
    data["engine"] = "axolotl"
    for dotted, value in changes.items():
        target = data
        *path, last = dotted.split("__")
        for key in path:
            target = target[key]
        target[last] = value
    return JobSpec.model_validate(data)


class RecordingReporter:
    def __init__(self) -> None:
        self.logs: list[tuple[str, str]] = []
        self.metrics: list[tuple[int, dict[str, float]]] = []

    def status(self, status, message="") -> None:
        pass

    def log(self, line: str, level: str = "info") -> None:
        self.logs.append((level, line))

    def metric(self, step: int, **values: float) -> None:
        self.metrics.append((step, dict(values)))

    def artifact(self, kind, uri, size_bytes=None, meta=None) -> None:
        pass

    def failure(self, code, detail) -> None:
        pass


def _ctx(
    tmp_path: Path,
    spec: JobSpec,
    train_file: str = "chat.jsonl",
    fmt: str = "chat",
    eval_file: str | None = None,
) -> tuple[RunContext, RecordingReporter]:
    eval_path = FIXTURES / eval_file if eval_file else None
    data = PreparedData(fmt, FIXTURES / train_file, eval_path, 16, 4 if eval_path else 0)
    rep = RecordingReporter()
    return RunContext(spec=spec, workdir=tmp_path, reporter=rep, dataset=data), rep


# --- Import isolation & supports() ---------------------------------------------------------------


def test_importing_the_engine_does_not_import_axolotl_or_torch():
    code = (
        "import sys, tuneflow_runner.engines.axolotl_engine; "
        "assert 'axolotl' not in sys.modules and 'torch' not in sys.modules"
    )
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def test_supports_checks_gpu_and_installation(monkeypatch):
    engine = AxolotlEngine()
    monkeypatch.setattr(axolotl_engine, "cuda_available", lambda: False)
    monkeypatch.setattr(axolotl_engine, "axolotl_installed", lambda: True)
    assert engine.supports(make_spec()) == "Axolotl needs a GPU"

    monkeypatch.setattr(axolotl_engine, "cuda_available", lambda: True)
    monkeypatch.setattr(axolotl_engine, "axolotl_installed", lambda: False)
    assert engine.supports(make_spec()) == "Axolotl is not installed on this machine"


def test_supports_methods_objectives_and_data_formats(monkeypatch):
    monkeypatch.setattr(axolotl_engine, "cuda_available", lambda: True)
    monkeypatch.setattr(axolotl_engine, "axolotl_installed", lambda: True)
    engine = AxolotlEngine()

    assert engine.supports(make_spec(method__type="qlora")) is None
    assert engine.supports(make_spec(method__type="lora")) is None
    assert engine.supports(make_spec(method__type="dora")) is None
    assert engine.supports(make_spec(method__type="full", method__lora=None)) is None
    assert engine.supports(make_spec(method__objective="dpo", data__format="preference")) is None
    assert engine.supports(make_spec(method__objective="orpo", data__format="preference")) is None
    assert engine.supports(make_spec(method__objective="kto", data__format="preference")) is None
    assert engine.supports(make_spec(method__objective="simpo", data__format="preference")) is None
    assert engine.supports(make_spec(method__objective="cpt", data__format="text")) is None

    # Unsupported objective or mismatched data format
    assert "grpo" in (engine.supports(make_spec(method__objective="grpo")) or "")
    assert "preference" in (engine.supports(make_spec(method__objective="dpo")) or "")
    assert "sft" in (engine.supports(make_spec(data__format="preference")) or "")
    assert engine.supports(make_spec(method__type="lora", method__lora=None)) is not None


# --- Config builder (golden YAML per method / format) --------------------------------------------


def test_golden_yaml_qlora_chat(tmp_path: Path):
    spec = make_spec(
        model__base="meta-llama/Llama-3.2-3B-Instruct",
        model__chat_template="llama3",
        model__load_in_4bit=True,
        model__max_seq_len=2048,
        data__format="chat",
        data__eval_split=0.1,
        method__type="qlora",
        method__objective="sft",
        method__lora={"r": 16, "alpha": 32, "dropout": 0.05, "target_modules": ["all-linear"]},
        train__epochs=3,
        train__lr=0.0002,
        train__batch_size=4,
        train__grad_accum=2,
        train__packing=True,
        train__scheduler="cosine",
        train__warmup_ratio=0.05,
        train__seed=7,
        train__save_every_steps=50,
    )
    cfg = build_config(spec, Path("/work/data/train.jsonl"), Path("/work/adapter"))
    rendered = yaml.safe_dump(cfg, sort_keys=False)
    parsed = yaml.safe_load(rendered)

    assert parsed == {
        "base_model": "meta-llama/Llama-3.2-3B-Instruct",
        "load_in_4bit": True,
        "load_in_8bit": False,
        "strict": False,
        "bf16": "auto",
        "tf32": False,
        "chat_template": "llama3",
        "adapter": "qlora",
        "lora_r": 16,
        "lora_alpha": 32,
        "lora_dropout": 0.05,
        "lora_target_linear": True,
        "sequence_len": 2048,
        "sample_packing": True,
        "micro_batch_size": 4,
        "gradient_accumulation_steps": 2,
        "num_epochs": 3.0,
        "learning_rate": 0.0002,
        "lr_scheduler": "cosine",
        "warmup_ratio": 0.05,
        "optimizer": "paged_adamw_8bit",
        "seed": 7,
        "logging_steps": 1,
        "val_set_size": 0.0,
        "output_dir": "/work/adapter",
        "save_total_limit": 2,
        "save_steps": 50,
        "datasets": [
            {
                "path": "/work/data/train.jsonl",
                "ds_type": "json",
                "type": "chat_template",
                "field_messages": "messages",
            }
        ],
    }


def test_golden_yaml_lora_instruction_explicit_modules():
    spec = make_spec(
        model__load_in_4bit=False,
        model__max_seq_len=512,
        data__format="instruction",
        data__eval_split=0.05,
        method__type="lora",
        method__objective="sft",
        method__lora={"r": 8, "alpha": 16, "dropout": 0.0, "target_modules": ["q_proj", "v_proj"]},
        train__packing=False,
    )
    cfg = build_config(spec, Path("/work/data/train.jsonl"), Path("/work/adapter"))
    parsed = yaml.safe_load(yaml.safe_dump(cfg, sort_keys=False))

    assert parsed["adapter"] == "lora"
    assert parsed["load_in_4bit"] is False
    assert parsed["optimizer"] == "adamw_torch"
    assert parsed["lora_target_modules"] == ["q_proj", "v_proj"]
    assert "lora_target_linear" not in parsed
    assert "chat_template" not in parsed
    assert parsed["val_set_size"] == 0.0
    assert parsed["save_total_limit"] == 2
    assert parsed["datasets"] == [
        {
            "path": "/work/data/train.jsonl",
            "ds_type": "json",
            "type": "chat_template",
            "field_messages": "messages",
        }
    ]


def test_golden_yaml_preference_dpo():
    spec = make_spec(
        data__format="preference",
        data__eval_split=0.15,
        method__type="qlora",
        method__objective="dpo",
        train__packing=True,  # packing must be disabled for RL objectives
    )
    cfg = build_config(spec, Path("/work/data/train.jsonl"), Path("/work/adapter"))
    parsed = yaml.safe_load(yaml.safe_dump(cfg, sort_keys=False))

    assert parsed["rl"] == "dpo"
    assert parsed["adapter"] == "qlora"
    assert parsed["load_in_4bit"] is True
    assert parsed["sample_packing"] is False
    assert parsed["val_set_size"] == 0.0
    assert parsed["datasets"] == [
        {
            "path": "/work/data/train.jsonl",
            "ds_type": "json",
            "type": "dpo",
            "field_prompt": "prompt",
            "field_chosen": "chosen",
            "field_rejected": "rejected",
        }
    ]


def test_golden_yaml_full_finetune_and_text_cpt():
    spec = make_spec(
        data__format="text",
        data__eval_split=0.0,
        method__type="full",
        method__objective="cpt",
        method__lora=None,
    )
    cfg = build_config(spec, Path("/work/data/train.jsonl"), Path("/work/adapter"))
    parsed = yaml.safe_load(yaml.safe_dump(cfg, sort_keys=False))

    assert "adapter" not in parsed
    assert "lora_r" not in parsed
    assert "rl" not in parsed
    assert parsed["load_in_4bit"] is False
    assert parsed["val_set_size"] == 0.0
    assert parsed["datasets"] == [
        {
            "path": "/work/data/train.jsonl",
            "ds_type": "json",
            "type": "completion",
            "field": "text",
        }
    ]


def test_golden_yaml_dora_sets_peft_use_dora():
    spec = make_spec(method__type="dora")
    cfg = build_config(spec, Path("/work/data/train.jsonl"), Path("/work/adapter"))
    assert cfg["adapter"] == "lora"
    assert cfg["peft_use_dora"] is True


def test_config_and_command_for_multi_gpu(tmp_path: Path):
    cfg_path = tmp_path / "axolotl.yaml"
    ds_path = tmp_path / "deepspeed_zero2.json"

    cfg = build_config(
        make_spec(), Path("/work/data/train.jsonl"), Path("/work/adapter"), deepspeed_config=ds_path
    )
    assert cfg["deepspeed"] == str(ds_path)

    single_cmd = build_command(cfg_path, num_gpus=1)
    assert single_cmd == [sys.executable, "-m", "axolotl.cli.train", str(cfg_path)]

    multi_cmd = build_command(cfg_path, num_gpus=4)
    assert multi_cmd == [
        "accelerate",
        "launch",
        "--num_processes",
        "4",
        "-m",
        "axolotl.cli.train",
        str(cfg_path),
    ]


# --- Log parser ----------------------------------------------------------------------------------


def test_log_parser_extracts_progress_and_loss_metrics():
    rep = RecordingReporter()
    parser = AxolotlLogParser(rep)

    parser.feed("Loading model weights...")
    parser.feed("  25%|██▌       | 5/20 [00:05<00:15,  1.00s/it]")
    parser.feed("{'loss': 1.8423, 'grad_norm': 0.91, 'learning_rate': 0.00019, 'epoch': 0.25}")
    parser.feed(" 100%|██████████| 20/20 [00:20<00:00,  1.00s/it]")
    parser.feed("[2026-12-10 00:01:02] [INFO] {'eval_loss': 1.12, 'epoch': 1.0}")

    assert len(rep.logs) == 5
    # Progress from tqdm
    assert (5, {"progress": pytest.approx(0.25)}) in rep.metrics
    # Loss dict with learning_rate renamed to lr and progress attached
    loss_events = [v for step, v in rep.metrics if "loss" in v and step == 5]
    assert len(loss_events) == 1
    assert loss_events[0]["loss"] == pytest.approx(1.8423)
    assert loss_events[0]["lr"] == pytest.approx(0.00019)
    assert loss_events[0]["epoch"] == pytest.approx(0.25)
    assert loss_events[0]["progress"] == pytest.approx(0.25)
    # Eval loss recorded
    assert parser.last_eval_loss == pytest.approx(1.12)


# --- Failure mapping -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("stderr", "expected_code"),
    [
        ("torch.cuda.OutOfMemoryError: CUDA out of memory. Tried to allocate 2.00 GiB", "out_of_memory"),
        ("RuntimeError: CUBLAS_STATUS_ALLOC_FAILED when calling cublasCreate", "out_of_memory"),
        ("huggingface_hub.errors.GatedRepoError: 403 Client Error: Forbidden", "model_access_denied"),
        ("401 Client Error: Unauthorized for url: https://huggingface.co/meta-llama/...", "model_access_denied"),
        ("huggingface_hub.errors.RepositoryNotFoundError: 404 Client Error", "model_not_found"),
        ("OSError: [Errno 28] No space left on device", "unknown"),
        ("ValueError: unexpected training crash", "unknown"),
    ],
)
def test_classify_failure_maps_known_errors(stderr: str, expected_code: str):
    err = classify_failure(1, stderr)
    assert isinstance(err, RunnerError)
    assert err.code == expected_code
    if "No space left on device" in stderr:
        assert "disk full" in err.detail.lower()


# --- Subprocess wrapper with fake command --------------------------------------------------------


def test_train_runs_subprocess_parses_logs_and_sets_adapter(tmp_path: Path, monkeypatch):
    fake_script = tmp_path / "fake_axolotl.py"
    fake_script.write_text(
        """
import pathlib, sys, yaml
cfg_path = pathlib.Path(sys.argv[1])
cfg = yaml.safe_load(cfg_path.read_text())
out = pathlib.Path(cfg["output_dir"])
out.mkdir(parents=True, exist_ok=True)
(out / "adapter_config.json").write_text('{"peft_type": "LORA"}')
print("  50%|█████     | 2/4 [00:01<00:01,  0.50s/it]", flush=True)
print("{'loss': 2.1, 'learning_rate': 0.0002, 'epoch': 0.5}", flush=True)
print(" 100%|██████████| 4/4 [00:02<00:00,  0.50s/it]", flush=True)
print("{'loss': 1.4, 'learning_rate': 0.0001, 'epoch': 1.0}", flush=True)
print("{'eval_loss': 1.25, 'epoch': 1.0}", flush=True)
""",
        encoding="utf-8",
    )

    monkeypatch.setattr(axolotl_engine, "gpu_count", lambda: 1)
    monkeypatch.setattr(
        axolotl_engine,
        "build_command",
        lambda config_path, num_gpus: [sys.executable, str(fake_script), str(config_path)],
    )

    ctx, rep = _ctx(tmp_path, make_spec(), eval_file="chat_eval.jsonl")
    engine = AxolotlEngine()
    engine.train(ctx)

    assert (tmp_path / "axolotl.yaml").exists()
    assert ctx.adapter_dir == tmp_path / "adapter"
    assert (ctx.adapter_dir / "adapter_config.json").exists()
    assert ctx.model_handle is not None
    assert any("loss" in v for _, v in rep.metrics)
    assert any(v.get("progress") == pytest.approx(1.0) for _, v in rep.metrics)
    # evaluate() picks up the eval_loss logged by Axolotl
    assert engine.evaluate(ctx) == {"eval_loss": pytest.approx(1.25)}


def test_train_multi_gpu_writes_deepspeed_zero2_config(tmp_path: Path, monkeypatch):
    seen_cmd: list[str] = []
    fake_script = tmp_path / "fake_multi.py"
    fake_script.write_text(
        """
import pathlib, sys, yaml
cfg = yaml.safe_load(pathlib.Path(sys.argv[1]).read_text())
out = pathlib.Path(cfg["output_dir"])
out.mkdir(parents=True, exist_ok=True)
(out / "adapter_config.json").write_text('{}')
""",
        encoding="utf-8",
    )

    real_build_command = axolotl_engine.build_command

    def spy_command(config_path: Path, num_gpus: int) -> list[str]:
        seen_cmd[:] = real_build_command(config_path, num_gpus)
        return [sys.executable, str(fake_script), str(config_path)]

    monkeypatch.setattr(axolotl_engine, "gpu_count", lambda: 2)
    monkeypatch.setattr(axolotl_engine, "build_command", spy_command)

    ctx, _ = _ctx(tmp_path, make_spec())
    AxolotlEngine().train(ctx)

    assert seen_cmd[:4] == ["accelerate", "launch", "--num_processes", "2"]
    ds_file = tmp_path / "deepspeed_zero2.json"
    assert ds_file.exists()
    ds_cfg = json.loads(ds_file.read_text())
    assert ds_cfg["zero_optimization"]["stage"] == 2
    saved_yaml = yaml.safe_load((tmp_path / "axolotl.yaml").read_text())
    assert saved_yaml["deepspeed"] == str(ds_file)


@pytest.mark.parametrize(
    ("error_line", "expected_code"),
    [
        ("torch.cuda.OutOfMemoryError: CUDA out of memory", "out_of_memory"),
        ("403 Client Error: Forbidden (gated repo)", "model_access_denied"),
        ("OSError: [Errno 28] No space left on device", "unknown"),
    ],
)
def test_train_maps_subprocess_failures(
    tmp_path: Path, monkeypatch, error_line: str, expected_code: str
):
    fake_script = tmp_path / "fail_axolotl.py"
    fake_script.write_text(
        f"import sys\nprint({error_line!r}, file=sys.stderr)\nsys.exit(1)\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(axolotl_engine, "gpu_count", lambda: 1)
    monkeypatch.setattr(
        axolotl_engine,
        "build_command",
        lambda config_path, num_gpus: [sys.executable, str(fake_script)],
    )

    ctx, _ = _ctx(tmp_path, make_spec())
    with pytest.raises(RunnerError) as err:
        AxolotlEngine().train(ctx)
    assert err.value.code == expected_code


# --- Post-training hooks: generate() and merge() -------------------------------------------------


def test_generate_loads_base_plus_peft_and_delegates(tmp_path: Path, monkeypatch):
    ctx, _ = _ctx(tmp_path, make_spec())
    adapter_dir = tmp_path / "adapter"
    adapter_dir.mkdir()
    ctx.adapter_dir = adapter_dir
    ctx.model_handle = axolotl_engine.AxolotlModelHandle(adapter_dir=adapter_dir)

    fake_base = MagicMock(name="base_model")
    fake_tok = MagicMock(name="tokenizer")
    fake_peft = MagicMock(name="peft_model")

    monkeypatch.setattr(axolotl_engine, "load_base", lambda spec: (fake_base, fake_tok))

    fake_peft_cls = MagicMock()
    fake_peft_cls.from_pretrained.return_value = fake_peft
    monkeypatch.setattr(axolotl_engine, "_load_peft_model", lambda base, path: fake_peft_cls.from_pretrained(base, path))

    captured: list[tuple[bool, list[str]]] = []

    def fake_generate_answers(handle, prompts, use_adapter, max_new_tokens):
        assert handle.model is fake_peft
        assert handle.tokenizer is fake_tok
        captured.append((use_adapter, prompts))
        return [f"{'after' if use_adapter else 'before'}:{p}" for p in prompts]

    monkeypatch.setattr(axolotl_engine, "generate_answers", fake_generate_answers)

    engine = AxolotlEngine()
    before = engine.generate(ctx, ["hi"], use_adapter=False)
    after = engine.generate(ctx, ["hi"], use_adapter=True)

    assert before == ["before:hi"]
    assert after == ["after:hi"]
    fake_peft_cls.from_pretrained.assert_called_once_with(fake_base, str(adapter_dir))
    assert captured == [(False, ["hi"]), (True, ["hi"])]


def test_merge_folds_adapter_and_saves_to_out_dir(tmp_path: Path, monkeypatch):
    ctx, _ = _ctx(tmp_path, make_spec())
    adapter_dir = tmp_path / "adapter"
    adapter_dir.mkdir()
    ctx.adapter_dir = adapter_dir
    ctx.model_handle = axolotl_engine.AxolotlModelHandle(adapter_dir=adapter_dir)

    merged_model = MagicMock(name="merged_model")
    fake_tok = MagicMock(name="tokenizer")

    monkeypatch.setattr(
        axolotl_engine,
        "_merge_adapter_weights",
        lambda spec, adir: (merged_model, fake_tok),
    )

    out = AxolotlEngine().merge(ctx, tmp_path / "merged")
    assert out == tmp_path / "merged"
    merged_model.save_pretrained.assert_called_once_with(str(tmp_path / "merged"))
    fake_tok.save_pretrained.assert_called_once_with(str(tmp_path / "merged"))


def test_train_terminates_subprocess_when_reporter_raises(tmp_path: Path, monkeypatch):
    fake_script = tmp_path / "fake_long_running.py"
    fake_script.write_text(
        """
import time
print("starting training", flush=True)
time.sleep(60)
""",
        encoding="utf-8",
    )

    spawned: list = []
    real_popen = axolotl_engine.subprocess.Popen

    def spy_popen(*args, **kwargs):
        proc = real_popen(*args, **kwargs)
        spawned.append(proc)
        return proc

    class ExplodingReporter(RecordingReporter):
        def log(self, line: str, level: str = "info") -> None:
            raise RuntimeError("reporter exploded")

    monkeypatch.setattr(axolotl_engine, "gpu_count", lambda: 1)
    monkeypatch.setattr(axolotl_engine.subprocess, "Popen", spy_popen)
    monkeypatch.setattr(
        axolotl_engine,
        "build_command",
        lambda config_path, num_gpus: [sys.executable, str(fake_script), str(config_path)],
    )

    ctx, _ = _ctx(tmp_path, make_spec())
    ctx.reporter = ExplodingReporter()

    with pytest.raises(RuntimeError, match="reporter exploded"):
        AxolotlEngine().train(ctx)

    assert len(spawned) == 1
    assert spawned[0].poll() is not None


def test_train_kills_subprocess_if_terminate_times_out(tmp_path: Path, monkeypatch):
    fake_script = tmp_path / "fake_stubborn.py"
    fake_script.write_text(
        """
import signal, time
signal.signal(signal.SIGTERM, signal.SIG_IGN)
print("ignoring sigterm", flush=True)
time.sleep(60)
""",
        encoding="utf-8",
    )

    spawned: list = []
    killed = {"called": False}
    real_popen = axolotl_engine.subprocess.Popen

    def spy_popen(*args, **kwargs):
        proc = real_popen(*args, **kwargs)
        orig_wait = proc.wait
        orig_kill = proc.kill

        def fast_wait(timeout=None):
            if timeout is not None:
                return orig_wait(timeout=0.05)
            return orig_wait()

        def spy_kill():
            killed["called"] = True
            return orig_kill()

        proc.wait = fast_wait  # type: ignore[method-assign]
        proc.kill = spy_kill  # type: ignore[method-assign]
        spawned.append(proc)
        return proc

    class ExplodingReporter(RecordingReporter):
        def log(self, line: str, level: str = "info") -> None:
            raise RuntimeError("reporter boom")

    monkeypatch.setattr(axolotl_engine, "gpu_count", lambda: 1)
    monkeypatch.setattr(axolotl_engine.subprocess, "Popen", spy_popen)
    monkeypatch.setattr(
        axolotl_engine,
        "build_command",
        lambda config_path, num_gpus: [sys.executable, str(fake_script), str(config_path)],
    )

    ctx, _ = _ctx(tmp_path, make_spec())
    ctx.reporter = ExplodingReporter()

    with pytest.raises(RuntimeError, match="reporter boom"):
        AxolotlEngine().train(ctx)

    assert len(spawned) == 1
    assert killed["called"] is True
    assert spawned[0].poll() is not None


def test_kto_dataset_entry_uses_kto_fields():
    spec = make_spec(
        data__format="preference",
        method__type="qlora",
        method__objective="kto",
    )
    cfg = build_config(spec, Path("/work/data/train.jsonl"), Path("/work/adapter"))
    assert cfg["rl"] == "kto"
    ds = cfg["datasets"][0]
    assert ds["type"] != "dpo"
    assert ds["field_prompt"] == "prompt"
    assert ds["field_completion"] == "completion"
    assert ds["field_label"] == "label"
    assert "field_chosen" not in ds
    assert "field_rejected" not in ds


def test_no_double_eval_split_and_uses_test_datasets():
    spec = make_spec(data__format="chat", data__eval_split=0.1)
    cfg = build_config(
        spec,
        Path("/work/data/train.jsonl"),
        Path("/work/adapter"),
        eval_path=Path("/work/data/eval.jsonl"),
    )
    assert cfg["val_set_size"] == 0.0
    assert cfg["test_datasets"] == [
        {
            "path": "/work/data/eval.jsonl",
            "ds_type": "json",
            "type": "chat_template",
            "field_messages": "messages",
        }
    ]


def test_train_restores_and_syncs_checkpoints(tmp_path: Path, monkeypatch):
    ckpt_store = tmp_path / "remote_ckpts"
    (ckpt_store / "checkpoint-10").mkdir(parents=True)
    (ckpt_store / "checkpoint-10" / "trainer_state.json").write_text('{"global_step": 10}', encoding="utf-8")

    fake_script = tmp_path / "fake_ckpt_train.py"
    fake_script.write_text(
        """
import json, pathlib, sys, yaml
cfg = yaml.safe_load(pathlib.Path(sys.argv[1]).read_text())
out = pathlib.Path(cfg["output_dir"])
(out / "checkpoint-20").mkdir(parents=True, exist_ok=True)
(out / "checkpoint-20" / "trainer_state.json").write_text(json.dumps({"global_step": 20}))
print("{'loss': 0.5, 'epoch': 1.0}", flush=True)
""",
        encoding="utf-8",
    )

    monkeypatch.setattr(axolotl_engine, "gpu_count", lambda: 1)
    monkeypatch.setattr(
        axolotl_engine,
        "build_command",
        lambda config_path, num_gpus: [sys.executable, str(fake_script), str(config_path)],
    )

    spec = make_spec(checkpoint_target=f"file://{ckpt_store}")
    ctx, _ = _ctx(tmp_path / "work", spec)
    ctx.workdir.mkdir(parents=True)

    AxolotlEngine().train(ctx)

    written_cfg = yaml.safe_load((ctx.workdir / "axolotl.yaml").read_text())
    assert written_cfg.get("resume_from_checkpoint") == str(ctx.workdir / "adapter" / "checkpoint-10")
    assert (ckpt_store / "checkpoint-20" / "trainer_state.json").is_file()


def test_ensure_loaded_full_finetune_uses_half_precision_dtype(tmp_path: Path, monkeypatch):
    import torch
    import transformers

    spec = make_spec(method__type="full", method__lora=None, model__load_in_4bit=False)
    ctx, _ = _ctx(tmp_path, spec)
    adapter_dir = tmp_path / "adapter"
    adapter_dir.mkdir()
    ctx.adapter_dir = adapter_dir
    ctx.model_handle = axolotl_engine.AxolotlModelHandle(adapter_dir=adapter_dir)

    seen_kwargs: dict = {}
    fake_model = MagicMock()
    fake_model.to.return_value = fake_model
    fake_tok = MagicMock()
    fake_tok.pad_token = "<pad>"

    def fake_from_pretrained(path, **kwargs):
        seen_kwargs.update(kwargs)
        return fake_model

    from tuneflow_runner.engines import trl_engine

    monkeypatch.setattr(axolotl_engine, "cuda_available", lambda: True)
    monkeypatch.setattr(trl_engine, "cuda_available", lambda: True)
    monkeypatch.setattr(torch.cuda, "is_bf16_supported", lambda: True)
    monkeypatch.setattr(transformers.AutoModelForCausalLM, "from_pretrained", fake_from_pretrained)
    monkeypatch.setattr(transformers.AutoTokenizer, "from_pretrained", lambda path: fake_tok)

    AxolotlEngine()._ensure_loaded(ctx)
    assert seen_kwargs.get("dtype") == torch.bfloat16
