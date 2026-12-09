"""The `trl` engine: transformers + peft + trl, on CPU or GPU.

Heavy libraries (torch, transformers, peft, trl) are imported inside functions so that picking
an engine, or running the fast tests, does not load them. The helpers here (datasets, trainer,
generation, evaluation) are shared with the Unsloth engine, which trains with the same TRL
trainers.
"""

from __future__ import annotations

import importlib.util
import json
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tuneflow_runner.engines import mapping
from tuneflow_runner.interfaces import PreparedData, RunContext, RunnerError
from tuneflow_runner.jobspec import JobSpec

TRL_OBJECTIVES = mapping.SUPPORTED_OBJECTIVES
PREFERENCE_OBJECTIVES = mapping.PREFERENCE_OBJECTIVES


@dataclass
class ModelHandle:
    """What train() leaves in ctx.model_handle for evaluate, compare and merge."""

    model: Any
    tokenizer: Any
    trainer: Any = None
    base_model: Any = None  # full fine-tunes only: the untouched base, loaded for "before" answers


def cuda_available() -> bool:
    import torch

    return torch.cuda.is_available()


def bitsandbytes_installed() -> bool:
    return importlib.util.find_spec("bitsandbytes") is not None


def data_mismatch(spec: JobSpec) -> str | None:
    """A reason when the objective cannot train on the data's format."""
    objective, fmt = spec.method.objective, spec.data.format
    if objective in PREFERENCE_OBJECTIVES and fmt != "preference":
        if objective == "kto":
            return (
                f"kto training needs preference data (prompt/completion/label or "
                f"prompt/chosen/rejected), not {fmt}"
            )
        return f"{objective} training needs preference data (prompt, chosen, rejected), not {fmt}"
    if objective == "sft" and fmt == "preference":
        return "sft training needs chat, instruction or text data, not preference data"
    if objective == "cpt" and fmt != "text":
        return f"cpt training needs plain text data ('text' format), not {fmt}"
    return None


def model_load_error(exc: BaseException) -> RunnerError | None:
    """Map a failure to fetch the base model to a FailureCode; None when it is not one."""
    from huggingface_hub.errors import GatedRepoError, HfHubHTTPError, RepositoryNotFoundError

    detail = f"could not load the base model: {exc}"
    if isinstance(exc, GatedRepoError):
        return RunnerError("model_access_denied", detail)
    if isinstance(exc, RepositoryNotFoundError):
        return RunnerError("model_not_found", detail)
    if isinstance(exc, HfHubHTTPError):
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status in (401, 403):
            return RunnerError("model_access_denied", detail)
        return RunnerError("download_failed", detail)
    if isinstance(exc, OSError):
        text = str(exc).lower()
        if "gated repo" in text or "access to model" in text:
            return RunnerError("model_access_denied", detail)
        if "not a valid model identifier" in text or "does not appear to have" in text:
            return RunnerError("model_not_found", detail)
        return RunnerError("download_failed", detail)
    return None


def _read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def prepare_kto_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalise KTO rows: keep (prompt, completion, label) or split preference pairs."""
    out: list[dict[str, Any]] = []
    for row in rows:
        if "completion" in row and "label" in row:
            out.append(
                {
                    "prompt": row["prompt"],
                    "completion": row["completion"],
                    "label": bool(row["label"]),
                }
            )
        elif "chosen" in row and "rejected" in row:
            out.append({"prompt": row["prompt"], "completion": row["chosen"], "label": True})
            out.append({"prompt": row["prompt"], "completion": row["rejected"], "label": False})
        else:
            raise RunnerError(
                "bad_data",
                "KTO rows must have either (prompt, completion, label) or (prompt, chosen, rejected)",
            )
    return out


def load_datasets(data: PreparedData, objective: str):
    """(train, eval) Hugging Face datasets from the canonical JSONL; eval is None if empty."""
    from datasets import Dataset

    def load(path: Path | None):
        if path is None:
            return None
        rows = _read_jsonl(path)
        if not rows:
            return None
        if objective == "kto":
            # KTO learns from single answers marked good or bad; split pairs when given.
            rows = prepare_kto_rows(rows)
        return Dataset.from_list(rows)

    return load(data.train_path), load(data.eval_path)


def trainer_args(spec: JobSpec, out_dir: Path) -> dict[str, Any]:
    """TrainingArguments kwargs plus objective settings, max length, and precision."""
    tm = mapping.trainer_for(spec)
    args = mapping.training_args(spec, out_dir)
    args["max_length"] = spec.model.max_seq_len
    args.update(tm.extra_args)
    if cuda_available():
        import torch

        bf16 = torch.cuda.is_bf16_supported()
        args["bf16"], args["fp16"] = bf16, not bf16
    else:
        # TRL configs default to bf16=True, which refuses to start on a CPU.
        args["bf16"], args["fp16"], args["use_cpu"] = False, False, True
    return args


def build_trainer(objective, model, tokenizer, train_ds, eval_ds, args, callbacks):
    """The TRL trainer for `objective`, built from TrainingArguments-style kwargs."""
    tm = mapping.trainer_for_objective(objective)
    trainer_cls, config_cls = mapping.resolve_trainer_classes(tm)
    return trainer_cls(
        model=model,
        args=config_cls(**args),
        train_dataset=train_ds,
        eval_dataset=eval_ds,
        processing_class=tokenizer,
        callbacks=callbacks,
    )


def generate_answers(
    handle: ModelHandle, prompts: list[str], use_adapter: bool, max_new_tokens: int
) -> list[str]:
    """Greedy answers with the chat template, one prompt at a time."""
    import torch

    model, tokenizer = handle.model, handle.tokenizer
    if use_adapter or not hasattr(model, "disable_adapter"):
        switch = nullcontext()
        if not use_adapter:  # full fine-tune: answer with the untouched base model
            model = handle.base_model
    else:
        switch = model.disable_adapter()

    model.eval()
    answers = []
    with switch, torch.no_grad():
        for prompt in prompts:
            inputs = tokenizer.apply_chat_template(
                [{"role": "user", "content": prompt}],
                add_generation_prompt=True,
                return_tensors="pt",
                return_dict=True,
            ).to(model.device)
            output = model.generate(
                **inputs,
                do_sample=False,
                max_new_tokens=max_new_tokens,
                pad_token_id=tokenizer.pad_token_id,
            )
            new_tokens = output[0, inputs["input_ids"].shape[1] :]
            answers.append(tokenizer.decode(new_tokens, skip_special_tokens=True).strip())
    return answers


def evaluate_handle(ctx: RunContext) -> dict[str, float]:
    """{"eval_loss": ...} on the eval split; {} when the run has no eval split."""
    handle: ModelHandle = ctx.model_handle
    if handle is None or handle.trainer is None or handle.trainer.eval_dataset is None:
        return {}
    metrics = handle.trainer.evaluate()
    return {"eval_loss": float(metrics["eval_loss"])}


def _dtype(torch):
    if cuda_available():
        return torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    return torch.float32


def load_base(spec: JobSpec):
    """(model, tokenizer) for the base model, 4-bit when the spec asks for it."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    kwargs: dict[str, Any] = {"dtype": _dtype(torch)}
    if mapping.load_in_4bit(spec):
        from transformers import BitsAndBytesConfig

        kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=kwargs["dtype"],
        )
        kwargs["device_map"] = {"": 0}
    try:
        tokenizer = AutoTokenizer.from_pretrained(spec.model.base)
        model = AutoModelForCausalLM.from_pretrained(spec.model.base, **kwargs)
    except Exception as exc:
        mapped = model_load_error(exc)
        if mapped is None:
            raise
        raise mapped from exc
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    if cuda_available() and "device_map" not in kwargs:
        model = model.to("cuda")
    return model, tokenizer


class TrlEngine:
    name = "trl"

    def supports(self, spec: JobSpec) -> str | None:
        objective = spec.method.objective
        if objective == "grpo":
            return mapping.GRPO_UNSUPPORTED_REASON
        if objective not in TRL_OBJECTIVES:
            return f"the {objective} objective is not available yet"
        mismatch = data_mismatch(spec)
        if mismatch:
            return mismatch
        if spec.method.type != "full" and spec.method.lora is None:
            return f"{spec.method.type} training needs adapter settings"
        if mapping.load_in_4bit(spec):
            if not cuda_available():
                return "4-bit training needs a GPU"
            if not bitsandbytes_installed():
                return "4-bit training needs the bitsandbytes package"
        return None

    def train(self, ctx: RunContext) -> None:
        from tuneflow_runner.engines.callbacks import MetricsCallback

        spec = ctx.spec
        objective = spec.method.objective
        mapping.validate_objective(objective)
        if mapping.dora_fell_back_from_4bit(spec):
            ctx.reporter.log(
                "DoRA cannot use 4-bit loading; falling back to 16-bit.",
                level="warning",
            )
        model, tokenizer = load_base(spec)
        lora = mapping.lora_config(spec)
        if lora is not None:
            from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training

            if mapping.load_in_4bit(spec):
                model = prepare_model_for_kbit_training(model)
            model = get_peft_model(model, LoraConfig(**lora))

        train_ds, eval_ds = load_datasets(ctx.dataset, objective)
        from tuneflow_runner.checkpoints import CheckpointSyncCallback, restore_latest_checkpoint

        checkpoints_dir = ctx.workdir / "checkpoints"
        callbacks: list[Any] = [MetricsCallback(ctx.reporter, total_steps=None)]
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
        trainer.save_model(str(adapter_dir))
        tokenizer.save_pretrained(str(adapter_dir))
        ctx.adapter_dir = adapter_dir
        ctx.model_handle = ModelHandle(model=trainer.model, tokenizer=tokenizer, trainer=trainer)

    def generate(
        self, ctx: RunContext, prompts: list[str], use_adapter: bool, max_new_tokens: int = 256
    ) -> list[str]:
        handle: ModelHandle = ctx.model_handle
        full_finetune = not hasattr(handle.model, "disable_adapter")
        if not use_adapter and full_finetune and handle.base_model is None:
            handle.base_model, _ = load_base(ctx.spec)
        return generate_answers(handle, prompts, use_adapter, max_new_tokens)

    def evaluate(self, ctx: RunContext) -> dict[str, float]:
        return evaluate_handle(ctx)

    def merge(self, ctx: RunContext, out_dir: Path) -> Path:
        """Merge into a fresh fp16 copy of the base on CPU.

        Reloading (instead of merging the training model in place) keeps ctx.model_handle
        usable and gives 4-bit runs a clean fp16 base to merge into.
        """
        import torch
        from transformers import AutoModelForCausalLM

        if ctx.adapter_dir is None:
            raise RunnerError("unknown", "nothing to merge: training did not save a model")
        fp16 = {"dtype": torch.float16, "device_map": "cpu"}
        if ctx.spec.method.type == "full":
            merged = AutoModelForCausalLM.from_pretrained(str(ctx.adapter_dir), **fp16)
        else:
            from peft import PeftModel

            try:
                base = AutoModelForCausalLM.from_pretrained(ctx.spec.model.base, **fp16)
            except OSError as exc:
                raise model_load_error(exc) from exc
            merged = PeftModel.from_pretrained(base, str(ctx.adapter_dir)).merge_and_unload()
        out_dir.mkdir(parents=True, exist_ok=True)
        merged.save_pretrained(str(out_dir))
        ctx.model_handle.tokenizer.save_pretrained(str(out_dir))
        return out_dir
