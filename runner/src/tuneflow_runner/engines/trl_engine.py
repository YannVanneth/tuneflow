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

TRL_OBJECTIVES = ("sft", "dpo", "orpo", "kto")
PREFERENCE_OBJECTIVES = ("dpo", "orpo", "kto")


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
        return f"{objective} training needs preference data (prompt, chosen, rejected), not {fmt}"
    if objective == "sft" and fmt == "preference":
        return "sft training needs chat, instruction or text data, not preference data"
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


def load_datasets(data: PreparedData, objective: str):
    """(train, eval) Hugging Face datasets from the canonical JSONL; eval is None if empty."""
    from datasets import Dataset

    def load(path: Path | None):
        if path is None:
            return None
        rows = _read_jsonl(path)
        if not rows:
            return None
        ds = Dataset.from_list(rows)
        if objective == "kto":
            # KTO learns from single answers marked good or bad, not from pairs.
            from trl.data_utils import unpair_preference_dataset

            ds = unpair_preference_dataset(ds)
        return ds

    return load(data.train_path), load(data.eval_path)


def trainer_args(spec: JobSpec, out_dir: Path) -> dict[str, Any]:
    """TrainingArguments kwargs plus what every TRL config adds: max length, precision."""
    args = mapping.training_args(spec, out_dir)
    args["max_length"] = spec.model.max_seq_len
    if spec.method.objective == "sft":
        args["packing"] = spec.train.packing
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
    if objective == "sft":
        from trl import SFTConfig as Config
        from trl import SFTTrainer as Trainer
    elif objective == "dpo":
        from trl import DPOConfig as Config
        from trl import DPOTrainer as Trainer
    elif objective == "kto":
        from trl import KTOConfig as Config
        from trl import KTOTrainer as Trainer
    elif objective == "orpo":
        # trl 1.x moved ORPO to trl.experimental.
        from trl.experimental.orpo import ORPOConfig as Config
        from trl.experimental.orpo import ORPOTrainer as Trainer
    else:
        raise RunnerError("unsupported_config", f"no trainer for the {objective} objective")
    return Trainer(
        model=model,
        args=Config(**args),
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
        model, tokenizer = load_base(spec)
        lora = mapping.lora_config(spec)
        if lora is not None:
            from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training

            if mapping.load_in_4bit(spec):
                model = prepare_model_for_kbit_training(model)
            model = get_peft_model(model, LoraConfig(**lora))

        train_ds, eval_ds = load_datasets(ctx.dataset, objective)
        trainer = build_trainer(
            objective,
            model,
            tokenizer,
            train_ds,
            eval_ds,
            trainer_args(spec, ctx.workdir / "checkpoints"),
            [MetricsCallback(ctx.reporter, total_steps=None)],
        )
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
