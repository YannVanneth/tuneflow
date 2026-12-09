"""Turn a run into the JobSpec the GPU runner executes (packages/jobspec/jobspec.schema.json)."""

from pathlib import Path
from urllib.parse import quote

from tuneflow_api.estimator import TrainPlan
from tuneflow_api.jobspec import JobSpec
from tuneflow_api.models import Dataset, Run
from tuneflow_api.runs.schemas import ModelCard

CALLBACK_TOKEN_ENV = "TF_CALLBACK_TOKEN"
HF_TOKEN_ENV = "TF_HF_TOKEN"
# Save a checkpoint every 50 optimizer steps when running on cheaper interruptible computers.
CHECKPOINT_EVERY_STEPS = 50


def callback_url(public_url: str, run_id: str) -> str:
    return f"{public_url.rstrip('/')}/api/runner/runs/{run_id}/events"


def data_url(public_url: str, run_id: str, token: str) -> str:
    return f"{public_url.rstrip('/')}/api/runner/runs/{run_id}/data?token={quote(token)}"


def questions_url(public_url: str, run_id: str, token: str) -> str:
    return f"{public_url.rstrip('/')}/api/runner/runs/{run_id}/data/questions?token={quote(token)}"


def questions_path(dataset: Dataset) -> Path:
    """The before/after test questions written next to a training file made from documents (builds/export.py)."""
    return Path(dataset.path).parent / f"{dataset.id}.questions.jsonl"


def compile_jobspec(
    *,
    run: Run,
    dataset: Dataset,
    model: ModelCard,
    plan: TrainPlan,
    public_url: str,
    token: str,
    hf_token_env: str | None = None,
    gguf_quant: str = "q4_k_m",
    compare: bool = True,
    allow_interruptible: bool = False,
) -> JobSpec:
    """A validated JobSpec. `token` is the run's *data* token and only goes into the data URLs (the training
    file, and the test questions when the dataset has some and `compare` is on, which turns on the before/after
    compare); the events token travels in the environment variable named by callback.token_env. The method,
    objective and settings come from `plan` (Autopilot's decision for runs created since M5)."""
    outputs = []
    if run.hf_repo:
        if not hf_token_env:
            raise ValueError("hf_repo needs hf_token_env")
        outputs.append({"type": "hf_hub", "repo_id": run.hf_repo, "private": True, "token_env": hf_token_env})
    spec = {
        "spec_version": 1,
        "run_id": run.id,
        "engine": "unsloth",
        "model": {"base": model.hf_id, "chat_template": None, "load_in_4bit": plan.method == "qlora",
                  "max_seq_len": plan.max_seq_len},
        "data": {"url": data_url(public_url, run.id, token), "format": dataset.format, "eval_split": 0.05},
        "method": {
            "type": plan.method,
            "objective": plan.objective or ("dpo" if dataset.format == "preference" else "sft"),
            "lora": {"r": plan.lora_r, "alpha": plan.lora_r, "dropout": 0, "target_modules": ["all-linear"]},
        },
        "train": {"epochs": plan.epochs, "lr": plan.lr, "batch_size": plan.batch_size,
                  "grad_accum": plan.grad_accum, "packing": False, "scheduler": "linear",
                  "warmup_ratio": 0.03, "seed": 42,
                  "save_every_steps": CHECKPOINT_EVERY_STEPS if allow_interruptible else None},
        "post": {"eval": True,
                 "compare_questions_url": questions_url(public_url, run.id, token)
                 if compare and questions_path(dataset).is_file() else None, "merge": True, "gguf": [gguf_quant]},
        "outputs": outputs,
        "checkpoint_target": f"hf://{run.hf_repo}/checkpoints/{run.id}" if (allow_interruptible and run.hf_repo) else None,
        "callback": {"url": callback_url(public_url, run.id), "token_env": CALLBACK_TOKEN_ENV},
    }
    return JobSpec.model_validate(spec)
