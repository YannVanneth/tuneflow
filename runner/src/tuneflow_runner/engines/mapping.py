"""Turn a JobSpec into trainer and adapter settings.

The dicts returned here are plain keyword arguments, so every engine (TRL, Unsloth) builds its
own config objects from the same mapping.
"""

from __future__ import annotations

import importlib
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from tuneflow_runner.interfaces import RunnerError
from tuneflow_runner.jobspec import JobSpec

# Test-only: cap the number of optimizer steps so a smoke run finishes in seconds.
SMOKE_MAX_STEPS_ENV = "TF_SMOKE_MAX_STEPS"

ALL_LINEAR = "all-linear"
DEFAULT_BETA = 0.1

PREFERENCE_OBJECTIVES: tuple[str, ...] = ("dpo", "orpo", "kto", "simpo")
SUPPORTED_OBJECTIVES: tuple[str, ...] = ("sft", "dpo", "orpo", "kto", "simpo", "cpt")
GRPO_UNSUPPORTED_REASON = (
    "GRPO training is not supported yet because it requires custom reward functions."
)


@dataclass(frozen=True)
class TrainerMapping:
    """Which TRL trainer/config class handles an objective and what extra kwargs it needs."""

    module: str
    trainer_class: str
    config_class: str
    fallback_module: str | None = None
    extra_args: dict[str, Any] = field(default_factory=dict)


def validate_objective(objective: str) -> None:
    """Fail fast before any GPU work when an objective cannot run."""
    if objective == "grpo":
        raise RunnerError("unsupported_config", GRPO_UNSUPPORTED_REASON)
    if objective not in SUPPORTED_OBJECTIVES:
        raise RunnerError("unsupported_config", f"no trainer for the {objective} objective")


def beta(spec: JobSpec) -> float:
    """Preference-loss beta from the spec when provided, otherwise DEFAULT_BETA (0.1)."""
    for obj in (spec.train, spec.method):
        value = getattr(obj, "beta", None)
        if value is not None:
            return float(value)
    return DEFAULT_BETA


def trainer_for_objective(
    objective: str, *, packing: bool = False, preference_beta: float = DEFAULT_BETA
) -> TrainerMapping:
    """Map an objective name to its TRL trainer class, config class, and objective kwargs."""
    validate_objective(objective)
    if objective == "sft":
        return TrainerMapping(
            module="trl",
            trainer_class="SFTTrainer",
            config_class="SFTConfig",
            extra_args={"packing": packing},
        )
    if objective == "dpo":
        return TrainerMapping(
            module="trl",
            trainer_class="DPOTrainer",
            config_class="DPOConfig",
            extra_args={"beta": preference_beta},
        )
    if objective == "orpo":
        # trl 1.x moved ORPO to trl.experimental; fall back to top-level trl if present there.
        return TrainerMapping(
            module="trl.experimental.orpo",
            trainer_class="ORPOTrainer",
            config_class="ORPOConfig",
            fallback_module="trl",
            extra_args={"beta": preference_beta},
        )
    if objective == "kto":
        return TrainerMapping(
            module="trl",
            trainer_class="KTOTrainer",
            config_class="KTOConfig",
            extra_args={"beta": preference_beta},
        )
    if objective == "simpo":
        # SimPO is CPOTrainer with loss_type="simpo" and cpo_alpha=0.
        return TrainerMapping(
            module="trl.experimental.cpo",
            trainer_class="CPOTrainer",
            config_class="CPOConfig",
            fallback_module="trl",
            extra_args={"loss_type": "simpo", "cpo_alpha": 0.0, "beta": preference_beta},
        )
    if objective == "cpt":
        # Continued pretraining: plain causal LM on packed plain-text rows.
        return TrainerMapping(
            module="trl",
            trainer_class="SFTTrainer",
            config_class="SFTConfig",
            extra_args={"packing": True, "dataset_text_field": "text"},
        )
    raise RunnerError("unsupported_config", f"no trainer for the {objective} objective")


def trainer_for(spec: JobSpec) -> TrainerMapping:
    """Map a JobSpec to its TRL trainer/config mapping and objective-specific kwargs."""
    return trainer_for_objective(
        spec.method.objective,
        packing=spec.train.packing,
        preference_beta=beta(spec),
    )


def resolve_trainer_classes(tm: TrainerMapping) -> tuple[type, type]:
    """Import and return (TrainerClass, ConfigClass) for a TrainerMapping."""
    modules = [tm.module]
    if tm.fallback_module:
        modules.append(tm.fallback_module)
    last_exc: Exception | None = None
    for mod_name in modules:
        try:
            mod = importlib.import_module(mod_name)
            return getattr(mod, tm.trainer_class), getattr(mod, tm.config_class)
        except (ImportError, AttributeError) as exc:
            last_exc = exc
    raise RunnerError(
        "unsupported_config",
        f"could not import {tm.trainer_class}/{tm.config_class}: {last_exc}",
    ) from last_exc


def dora_fell_back_from_4bit(spec: JobSpec) -> bool:
    """True when the spec asked for DoRA with 4-bit loading and must fall back to 16-bit."""
    return spec.method.type == "dora" and spec.model.load_in_4bit


def load_in_4bit(spec: JobSpec) -> bool:
    """QLoRA loads in 4-bit; DoRA uses 16-bit; other methods follow model.load_in_4bit."""
    if spec.method.type == "dora":
        return False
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
