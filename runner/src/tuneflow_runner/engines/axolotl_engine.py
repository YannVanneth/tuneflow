"""The `axolotl` engine: generates an Axolotl YAML config and runs training in a subprocess.

Supports single-GPU (`python -m axolotl.cli.train <config>`) and multi-GPU (`accelerate launch`
with DeepSpeed ZeRO-2) runs, live log parsing into the Reporter, failure classification, and
post-training hooks (`generate`, `evaluate`, `merge`) via transformers + peft.

Heavy libraries (`torch`, `transformers`, `peft`, `axolotl`) are never imported at module level.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from tuneflow_runner.engines import mapping
from tuneflow_runner.engines.trl_engine import (
    ModelHandle,
    _dtype,
    cuda_available,
    generate_answers,
    load_base,
    model_load_error,
)
from tuneflow_runner.interfaces import Reporter, RunContext, RunnerError
from tuneflow_runner.jobspec import JobSpec

AXOLOTL_OBJECTIVES = ("sft", "dpo", "orpo", "kto", "simpo", "cpt")
PREFERENCE_OBJECTIVES = ("dpo", "orpo", "kto", "simpo")

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[a-zA-Z]")
_TQDM_STEP_RE = re.compile(r"(?<!\d)(\d+)\s*/\s*(\d+)\s*\[")
_DICT_RE = re.compile(r"\{[^{}]+\}")

_METRIC_RENAMES = {"learning_rate": "lr"}
_METRIC_SKIP = {"total_flos", "num_input_tokens_seen"}
_METRIC_KEYS = frozenset({"loss", "eval_loss", "learning_rate", "lr", "epoch", "grad_norm"})

DEEPSPEED_ZERO2: dict[str, Any] = {
    "bf16": {"enabled": "auto"},
    "fp16": {"enabled": "auto"},
    "zero_optimization": {
        "stage": 2,
        "offload_optimizer": {"device": "none"},
        "allgather_partitions": True,
        "allgather_bucket_size": 2e8,
        "overlap_comm": True,
        "reduce_scatter": True,
        "reduce_bucket_size": 2e8,
        "contiguous_gradients": True,
    },
    "gradient_accumulation_steps": "auto",
    "gradient_clipping": "auto",
    "train_batch_size": "auto",
    "train_micro_batch_size_per_gpu": "auto",
}


@dataclass
class AxolotlModelHandle:
    """Lazy handle left in ctx.model_handle by train() for evaluate, compare, and merge."""

    adapter_dir: Path
    last_eval_loss: float | None = None
    model: Any = None
    tokenizer: Any = None
    base_model: Any = None


def axolotl_installed() -> bool:
    return "axolotl" in sys.modules or importlib.util.find_spec("axolotl") is not None


def gpu_count() -> int:
    if not cuda_available():
        return 0
    import torch

    return int(torch.cuda.device_count())


def _data_mismatch(spec: JobSpec) -> str | None:
    objective, fmt = spec.method.objective, spec.data.format
    if objective in PREFERENCE_OBJECTIVES and fmt != "preference":
        return f"{objective} training needs preference data (prompt, chosen, rejected), not {fmt}"
    if objective == "sft" and fmt == "preference":
        return "sft training needs chat, instruction or text data, not preference data"
    if objective == "cpt" and fmt != "text":
        return f"cpt training needs text data, not {fmt}"
    return None


def _dataset_entry(spec: JobSpec, train_path: Path) -> dict[str, Any]:
    fmt = spec.data.format
    path = str(train_path)
    if fmt in ("chat", "instruction"):
        return {
            "path": path,
            "ds_type": "json",
            "type": "chat_template",
            "field_messages": "messages",
        }
    if fmt == "preference":
        if spec.method.objective == "kto":
            return {
                "path": path,
                "ds_type": "json",
                "type": "user_defined.default",
                "field_prompt": "prompt",
                "field_completion": "completion",
                "field_label": "label",
            }
        return {
            "path": path,
            "ds_type": "json",
            "type": "dpo",
            "field_prompt": "prompt",
            "field_chosen": "chosen",
            "field_rejected": "rejected",
        }
    return {
        "path": path,
        "ds_type": "json",
        "type": "completion",
        "field": "text",
    }


def build_config(
    spec: JobSpec,
    train_path: Path,
    output_dir: Path,
    *,
    eval_path: Path | None = None,
    deepspeed_config: Path | None = None,
    resume_from_checkpoint: str | None = None,
) -> dict[str, Any]:
    """Build an Axolotl YAML config dict from a JobSpec."""
    use_4bit = mapping.load_in_4bit(spec)
    cfg: dict[str, Any] = {
        "base_model": spec.model.base,
        "load_in_4bit": use_4bit,
        "load_in_8bit": False,
        "strict": False,
        "bf16": "auto",
        "tf32": False,
    }
    if spec.model.chat_template is not None:
        cfg["chat_template"] = spec.model.chat_template

    method_type = spec.method.type
    if method_type != "full":
        lora = spec.method.lora
        if lora is None:
            raise RunnerError("unsupported_config", f"{method_type} training needs adapter settings")
        cfg["adapter"] = "qlora" if use_4bit else "lora"
        if method_type == "dora":
            cfg["peft_use_dora"] = True
        cfg["lora_r"] = lora.r
        cfg["lora_alpha"] = lora.alpha
        cfg["lora_dropout"] = lora.dropout
        targets = mapping.target_modules(spec)
        if targets == mapping.ALL_LINEAR:
            cfg["lora_target_linear"] = True
        else:
            cfg["lora_target_modules"] = targets

    if spec.method.objective in PREFERENCE_OBJECTIVES:
        cfg["rl"] = spec.method.objective

    packing = spec.train.packing and spec.method.objective not in PREFERENCE_OBJECTIVES
    cfg.update(
        {
            "sequence_len": spec.model.max_seq_len,
            "sample_packing": packing,
            "micro_batch_size": spec.train.batch_size,
            "gradient_accumulation_steps": spec.train.grad_accum,
            "num_epochs": spec.train.epochs,
            "learning_rate": spec.train.lr,
            "lr_scheduler": spec.train.scheduler,
            "warmup_ratio": spec.train.warmup_ratio,
            "optimizer": "paged_adamw_8bit" if use_4bit else "adamw_torch",
            "seed": spec.train.seed,
            "logging_steps": 1,
            "val_set_size": 0.0,
            "output_dir": str(output_dir),
            "save_total_limit": 2,
        }
    )
    if spec.train.save_every_steps is not None:
        cfg["save_steps"] = spec.train.save_every_steps
    smoke_steps = os.environ.get(mapping.SMOKE_MAX_STEPS_ENV)
    if smoke_steps:
        cfg["max_steps"] = int(smoke_steps)
    if deepspeed_config is not None:
        cfg["deepspeed"] = str(deepspeed_config)
    if resume_from_checkpoint is not None:
        cfg["resume_from_checkpoint"] = resume_from_checkpoint

    cfg["datasets"] = [_dataset_entry(spec, train_path)]
    if eval_path is not None:
        cfg["test_datasets"] = [_dataset_entry(spec, eval_path)]
    return cfg


def build_command(config_path: Path, num_gpus: int) -> list[str]:
    """Launch command: `accelerate launch` on multi-GPU, else `python -m axolotl.cli.train`."""
    if num_gpus > 1:
        return [
            "accelerate",
            "launch",
            "--num_processes",
            str(num_gpus),
            "-m",
            "axolotl.cli.train",
            str(config_path),
        ]
    return [sys.executable, "-m", "axolotl.cli.train", str(config_path)]


class AxolotlLogParser:
    """Streams Axolotl stdout/stderr lines into Reporter log and metric events."""

    def __init__(self, reporter: Reporter) -> None:
        self.reporter = reporter
        self.current_step = 0
        self.total_steps: int | None = None
        self.last_eval_loss: float | None = None
        self._last_progress_step = -1

    def feed(self, raw_line: str) -> None:
        line = _ANSI_RE.sub("", raw_line).strip()
        if not line:
            return
        self.reporter.log(line)

        step_match = _TQDM_STEP_RE.search(line)
        if step_match:
            step = int(step_match.group(1))
            total = int(step_match.group(2))
            if total > 0 and step <= total:
                self.current_step = max(self.current_step, step)
                self.total_steps = total
                if step != self._last_progress_step:
                    self._last_progress_step = step
                    self.reporter.metric(step, progress=min(1.0, step / total))

        metrics = _parse_metric_dict(line)
        if metrics:
            if "eval_loss" in metrics:
                self.last_eval_loss = metrics["eval_loss"]
            if self.current_step == 0 and self._last_progress_step < 0:
                self.current_step += 1
            if self.total_steps:
                metrics.setdefault("progress", min(1.0, self.current_step / self.total_steps))
            self.reporter.metric(self.current_step, **metrics)


def _parse_metric_dict(line: str) -> dict[str, float]:
    """Extract numeric HF Trainer metrics from a log line like `{'loss': 1.2, 'epoch': 0.5}`."""
    for match in _DICT_RE.finditer(line):
        snippet = match.group(0)
        try:
            obj = ast.literal_eval(snippet)
        except (SyntaxError, ValueError):
            continue
        if not isinstance(obj, dict) or not (_METRIC_KEYS & set(obj)):
            continue
        values: dict[str, float] = {}
        for key, value in obj.items():
            if not isinstance(key, str) or key in _METRIC_SKIP:
                continue
            if isinstance(value, bool) or not isinstance(value, int | float):
                continue
            fval = float(value)
            if math.isfinite(fval):
                values[_METRIC_RENAMES.get(key, key)] = fval
        if values:
            return values
    return {}


def classify_failure(returncode: int, output: str) -> RunnerError:
    """Map Axolotl subprocess error output to a schema-valid FailureCode."""
    lower = output.lower()
    tail = _last_meaningful_line(output)

    if any(
        token in lower
        for token in (
            "out of memory",
            "outofmemoryerror",
            "cublas_status_alloc_failed",
            "cudnn_status_alloc_failed",
        )
    ):
        return RunnerError("out_of_memory", f"axolotl ran out of GPU memory: {tail}")

    if any(
        token in lower
        for token in (
            "gatedrepoerror",
            "gated repo",
            "401 client error",
            "403 client error",
            "401 unauthorized",
            "403 forbidden",
            "access to model",
        )
    ):
        return RunnerError("model_access_denied", f"axolotl could not access the model: {tail}")

    if any(
        token in lower
        for token in (
            "repositorynotfounderror",
            "revisionnotfounderror",
            "404 client error",
            "is not a local folder and is not a valid model identifier",
        )
    ):
        return RunnerError("model_not_found", f"axolotl could not find the model: {tail}")

    if any(
        token in lower
        for token in ("localentrynotfounderror", "connectionerror", "connection reset", "readtimeout")
    ):
        return RunnerError("download_failed", f"axolotl failed to download model files: {tail}")

    if any(
        token in lower
        for token in ("no space left on device", "enospc", "disk quota exceeded", "not enough space")
    ):
        return RunnerError("unknown", f"disk full: {tail}")

    return RunnerError("unknown", f"axolotl exited with code {returncode}: {tail}")


def _last_meaningful_line(output: str) -> str:
    for line in reversed(output.splitlines()):
        stripped = line.strip()
        if stripped:
            return stripped[-400:]
    return "no output"


def _load_peft_model(base_model: Any, adapter_dir: str) -> Any:
    from peft import PeftModel

    return PeftModel.from_pretrained(base_model, adapter_dir)


def _merge_adapter_weights(spec: JobSpec, adapter_dir: Path) -> tuple[Any, Any]:
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    fp16 = {"dtype": torch.float16, "device_map": "cpu"}
    if spec.method.type == "full":
        merged = AutoModelForCausalLM.from_pretrained(str(adapter_dir), **fp16)
    else:
        from peft import PeftModel

        try:
            base = AutoModelForCausalLM.from_pretrained(spec.model.base, **fp16)
        except Exception as exc:
            mapped = model_load_error(exc)
            if mapped is None:
                raise
            raise mapped from exc
        merged = PeftModel.from_pretrained(base, str(adapter_dir)).merge_and_unload()

    tok_source = str(adapter_dir) if (adapter_dir / "tokenizer_config.json").exists() else spec.model.base
    tokenizer = AutoTokenizer.from_pretrained(tok_source)
    return merged, tokenizer


def _sync_new_checkpoints(adapter_dir: Path, ctx: RunContext, synced: set[str]) -> None:
    """Sync any newly completed `checkpoint-<N>` folders in `adapter_dir` to `checkpoint_target`."""
    if not ctx.spec.checkpoint_target or not adapter_dir.is_dir():
        return
    from tuneflow_runner.checkpoints import _step_of, sync_checkpoint

    candidates = sorted(
        (
            (step, child)
            for child in adapter_dir.iterdir()
            if child.is_dir() and child.name not in synced and (step := _step_of(child.name)) is not None
        ),
        key=lambda item: item[0],
    )
    for _, ckpt in candidates:
        if not (ckpt / "trainer_state.json").is_file():
            continue
        try:
            sync_checkpoint(ckpt, ctx)
            synced.add(ckpt.name)
        except Exception as exc:  # noqa: BLE001 - never crash training on a transient upload hiccup
            ctx.reporter.log(f"Checkpoint sync failed for {ckpt.name}: {exc}", "warning")


class AxolotlEngine:
    name = "axolotl"

    def supports(self, spec: JobSpec) -> str | None:
        if not cuda_available():
            return "Axolotl needs a GPU"
        if not axolotl_installed():
            return "Axolotl is not installed on this machine"
        objective = spec.method.objective
        if objective not in AXOLOTL_OBJECTIVES:
            return f"the Axolotl engine cannot train the {objective} objective yet"
        if spec.method.type != "full" and spec.method.lora is None:
            return f"{spec.method.type} training needs adapter settings"
        return _data_mismatch(spec)

    def train(self, ctx: RunContext) -> None:
        if ctx.dataset is None:
            raise RunnerError("bad_data", "no prepared training data: prepare_data must run first")

        adapter_dir = ctx.workdir / "adapter"
        n_gpus = gpu_count()
        ds_path: Path | None = None
        if n_gpus > 1:
            ds_path = ctx.workdir / "deepspeed_zero2.json"
            ds_path.write_text(json.dumps(DEEPSPEED_ZERO2, indent=2), encoding="utf-8")

        from tuneflow_runner.checkpoints import restore_latest_checkpoint

        resume_from = restore_latest_checkpoint(ctx, adapter_dir)
        synced: set[str] = {Path(resume_from).name} if resume_from is not None else set()

        cfg = build_config(
            ctx.spec,
            ctx.dataset.train_path,
            adapter_dir,
            eval_path=ctx.dataset.eval_path,
            deepspeed_config=ds_path,
            resume_from_checkpoint=resume_from,
        )
        config_path = ctx.workdir / "axolotl.yaml"
        config_path.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")

        cmd = build_command(config_path, n_gpus)
        parser = AxolotlLogParser(ctx.reporter)
        recent: deque[str] = deque(maxlen=200)

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                recent.append(line.rstrip("\n"))
                parser.feed(line)
                _sync_new_checkpoints(adapter_dir, ctx, synced)
            returncode = proc.wait()
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            if proc.stdout is not None:
                proc.stdout.close()
            _sync_new_checkpoints(adapter_dir, ctx, synced)

        if returncode != 0:
            raise classify_failure(returncode, "\n".join(recent))

        ctx.adapter_dir = adapter_dir
        ctx.model_handle = AxolotlModelHandle(
            adapter_dir=adapter_dir,
            last_eval_loss=parser.last_eval_loss,
        )

    def _ensure_loaded(self, ctx: RunContext, *, need_base: bool = False) -> ModelHandle:
        handle: AxolotlModelHandle = ctx.model_handle
        if handle is None or ctx.adapter_dir is None:
            raise RunnerError("unknown", "axolotl model is not available: training did not finish")
        if handle.model is None:
            if ctx.spec.method.type == "full":
                import torch
                from transformers import AutoModelForCausalLM, AutoTokenizer

                handle.tokenizer = AutoTokenizer.from_pretrained(str(handle.adapter_dir))
                if handle.tokenizer.pad_token is None:
                    handle.tokenizer.pad_token = handle.tokenizer.eos_token
                handle.model = AutoModelForCausalLM.from_pretrained(
                    str(handle.adapter_dir), dtype=_dtype(torch)
                )
                if cuda_available():
                    handle.model = handle.model.to("cuda")
            else:
                base, tokenizer = load_base(ctx.spec)
                handle.model = _load_peft_model(base, str(handle.adapter_dir))
                handle.tokenizer = tokenizer
        if need_base and ctx.spec.method.type == "full" and handle.base_model is None:
            handle.base_model, _ = load_base(ctx.spec)
        return ModelHandle(
            model=handle.model,
            tokenizer=handle.tokenizer,
            base_model=handle.base_model,
        )

    def generate(
        self, ctx: RunContext, prompts: list[str], use_adapter: bool, max_new_tokens: int = 256
    ) -> list[str]:
        model_handle = self._ensure_loaded(ctx, need_base=not use_adapter)
        return generate_answers(model_handle, prompts, use_adapter, max_new_tokens)

    def evaluate(self, ctx: RunContext) -> dict[str, float]:
        if ctx.dataset is None or ctx.dataset.eval_path is None:
            return {}
        handle: AxolotlModelHandle | None = ctx.model_handle
        if handle is not None and handle.last_eval_loss is not None:
            return {"eval_loss": float(handle.last_eval_loss)}

        import torch

        model_handle = self._ensure_loaded(ctx)
        model, tokenizer = model_handle.model, model_handle.tokenizer
        model.eval()

        losses: list[float] = []
        with ctx.dataset.eval_path.open(encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh if line.strip()]
        if not rows:
            return {}

        with torch.no_grad():
            for row in rows:
                if "messages" in row:
                    text = tokenizer.apply_chat_template(row["messages"], tokenize=False)
                elif "text" in row:
                    text = row["text"]
                else:
                    text = f"{row.get('prompt', '')}\n{row.get('chosen', '')}"
                encoded = tokenizer(
                    text,
                    return_tensors="pt",
                    truncation=True,
                    max_length=ctx.spec.model.max_seq_len,
                ).to(model.device)
                out = model(**encoded, labels=encoded["input_ids"])
                losses.append(float(out.loss.item()))
        return {"eval_loss": sum(losses) / len(losses)}

    def merge(self, ctx: RunContext, out_dir: Path) -> Path:
        if ctx.adapter_dir is None:
            raise RunnerError("unknown", "nothing to merge: training did not save a model")
        merged, tokenizer = _merge_adapter_weights(ctx.spec, ctx.adapter_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        merged.save_pretrained(str(out_dir))
        tokenizer.save_pretrained(str(out_dir))
        return out_dir
