"""The `unsloth` engine: Unsloth's fast LoRA/QLoRA loaders with the TRL trainers, GPU only.

`unsloth` is imported inside train(), never at module level: it needs CUDA, it is installed only
in the GPU image, and it must be imported before trl/transformers so that its patches apply.
"""

from __future__ import annotations

import importlib
import importlib.util
import sys
from pathlib import Path

from tuneflow_runner.engines import mapping
from tuneflow_runner.engines.trl_engine import (
    ModelHandle,
    build_trainer,
    cuda_available,
    data_mismatch,
    evaluate_handle,
    generate_answers,
    load_datasets,
    trainer_args,
)
from tuneflow_runner.interfaces import RunContext, RunnerError
from tuneflow_runner.jobspec import JobSpec

UNSLOTH_OBJECTIVES = mapping.SUPPORTED_OBJECTIVES
# Unsloth wants module names; these are every linear layer of the Llama-style models it supports.
ALL_LINEAR_MODULES = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]

__all__ = ["UnslothEngine", "build_trainer", "cuda_available"]


def unsloth_installed() -> bool:
    return "unsloth" in sys.modules or importlib.util.find_spec("unsloth") is not None


class UnslothEngine:
    name = "unsloth"

    def supports(self, spec: JobSpec) -> str | None:
        objective = spec.method.objective
        if objective == "grpo":
            return mapping.GRPO_UNSUPPORTED_REASON
        if not cuda_available():
            return "Unsloth needs a GPU"
        if not unsloth_installed():
            return "Unsloth is not installed on this machine"
        if objective not in UNSLOTH_OBJECTIVES:
            return f"the Unsloth engine cannot train the {objective} objective yet"
        if spec.method.type not in ("lora", "qlora", "dora") or spec.method.lora is None:
            return f"the Unsloth engine trains LoRA, QLoRA or DoRA adapters, not {spec.method.type}"
        return data_mismatch(spec)

    def train(self, ctx: RunContext) -> None:
        spec = ctx.spec
        objective = spec.method.objective
        mapping.validate_objective(objective)

        unsloth = importlib.import_module("unsloth")  # before trl, so Unsloth can patch it

        from tuneflow_runner.engines.callbacks import MetricsCallback

        lora = mapping.lora_config(spec)
        if lora is None:
            raise RunnerError("unsupported_config", "the Unsloth engine needs adapter settings")
        targets = lora["target_modules"]
        if targets == mapping.ALL_LINEAR:
            targets = list(ALL_LINEAR_MODULES)

        if mapping.dora_fell_back_from_4bit(spec):
            ctx.reporter.log(
                "DoRA cannot use 4-bit loading; falling back to 16-bit.",
                level="warning",
            )

        flm = unsloth.FastLanguageModel
        model, tokenizer = flm.from_pretrained(
            model_name=spec.model.base,
            max_seq_length=spec.model.max_seq_len,
            load_in_4bit=mapping.load_in_4bit(spec),
            dtype=None,
        )
        peft_kwargs = {
            "r": lora["r"],
            "lora_alpha": lora["lora_alpha"],
            "lora_dropout": lora["lora_dropout"],
            "target_modules": targets,
            "bias": "none",
            "use_gradient_checkpointing": "unsloth",
            "random_state": spec.train.seed,
            "max_seq_length": spec.model.max_seq_len,
        }
        if lora["use_dora"]:
            peft_kwargs["use_dora"] = True
        model = flm.get_peft_model(model, **peft_kwargs)
        if objective in mapping.PREFERENCE_OBJECTIVES:
            unsloth.PatchDPOTrainer()

        train_ds, eval_ds = load_datasets(ctx.dataset, objective)
        from tuneflow_runner.checkpoints import CheckpointSyncCallback, restore_latest_checkpoint

        checkpoints_dir = ctx.workdir / "checkpoints"
        callbacks = [MetricsCallback(ctx.reporter, total_steps=None)]
        if spec.checkpoint_target:
            callbacks.append(CheckpointSyncCallback(ctx))
        trainer = build_trainer(
            objective,
            model,
            tokenizer,
            train_ds,
            eval_ds,
            trainer_args(spec, checkpoints_dir),
            callbacks,
        )
        resume_from = restore_latest_checkpoint(ctx, checkpoints_dir)
        if resume_from is not None:
            trainer.train(resume_from_checkpoint=resume_from)
        else:
            trainer.train()

        adapter_dir = ctx.workdir / "adapter"
        model.save_pretrained(str(adapter_dir))
        tokenizer.save_pretrained(str(adapter_dir))
        ctx.adapter_dir = adapter_dir
        ctx.model_handle = ModelHandle(model=model, tokenizer=tokenizer, trainer=trainer)

    def generate(
        self, ctx: RunContext, prompts: list[str], use_adapter: bool, max_new_tokens: int = 256
    ) -> list[str]:
        unsloth = importlib.import_module("unsloth")
        unsloth.FastLanguageModel.for_inference(ctx.model_handle.model)
        return generate_answers(ctx.model_handle, prompts, use_adapter, max_new_tokens)

    def evaluate(self, ctx: RunContext) -> dict[str, float]:
        return evaluate_handle(ctx)

    def merge(self, ctx: RunContext, out_dir: Path) -> Path:
        handle: ModelHandle = ctx.model_handle
        handle.model.save_pretrained_merged(
            str(out_dir), handle.tokenizer, save_method="merged_16bit"
        )
        return out_dir
