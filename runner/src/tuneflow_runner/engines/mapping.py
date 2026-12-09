"""Turn a JobSpec into trainer and adapter settings.

The dicts returned here are plain keyword arguments, so every engine (TRL, Unsloth) builds its
own config objects from the same mapping.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from tuneflow_runner.jobspec import JobSpec

# Test-only: cap the number of optimizer steps so a smoke run finishes in seconds.
SMOKE_MAX_STEPS_ENV = "TF_SMOKE_MAX_STEPS"

ALL_LINEAR = "all-linear"


def load_in_4bit(spec: JobSpec) -> bool:
    """QLoRA always loads the base model in 4-bit; other methods follow model.load_in_4bit."""
    return spec.method.type == "qlora" or spec.model.load_in_4bit


def target_modules(spec: JobSpec) -> str | list[str]:
    """["all-linear"] becomes the string "all-linear", which peft expands itself."""
    lora = spec.method.lora
    names = [m.root for m in lora.target_modules] if lora else [ALL_LINEAR]
    return ALL_LINEAR if names == [ALL_LINEAR] else names


def lora_config(spec: JobSpec) -> dict[str, Any] | None:
    """peft LoraConfig kwargs, or None for a full fine-tune."""
    if spec.method.type == "full":
        return None
    lora = spec.method.lora
    if lora is None:
        raise ValueError(f"method {spec.method.type!r} needs lora settings")
    return {
        "r": lora.r,
        "lora_alpha": lora.alpha,
        "lora_dropout": lora.dropout,
        "target_modules": target_modules(spec),
        "use_dora": spec.method.type == "dora",
        "bias": "none",
        "task_type": "CAUSAL_LM",
    }


def training_args(spec: JobSpec, out_dir: Path) -> dict[str, Any]:
    """transformers TrainingArguments kwargs shared by every TRL config class."""
    train = spec.train
    args: dict[str, Any] = {
        "output_dir": str(out_dir),
        "num_train_epochs": train.epochs,
        "learning_rate": train.lr,
        "per_device_train_batch_size": train.batch_size,
        "per_device_eval_batch_size": train.batch_size,
        "gradient_accumulation_steps": train.grad_accum,
        "lr_scheduler_type": train.scheduler,
        # transformers 5 dropped warmup_ratio: a warmup_steps value below 1 is a ratio.
        "warmup_steps": train.warmup_ratio,
        "seed": train.seed,
        "logging_steps": 1,
        "report_to": "none",
        "save_strategy": "no",
        # Evaluation runs as its own stage after training.
        "eval_strategy": "no",
        "include_num_input_tokens_seen": True,
    }
    if train.save_every_steps is not None:
        args["save_strategy"] = "steps"
        args["save_steps"] = train.save_every_steps
        # Keep only the newest checkpoints: each one is a full copy that fills the disk.
        args["save_total_limit"] = 2
    smoke_steps = os.environ.get(SMOKE_MAX_STEPS_ENV)
    if smoke_steps:
        args["max_steps"] = int(smoke_steps)
    return args
