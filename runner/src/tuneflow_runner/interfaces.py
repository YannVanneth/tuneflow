"""The contracts every part of the runner is built against.

The pipeline runs stages in order over one RunContext. Training engines implement Engine,
upload targets implement Uploader, and everything reports through Reporter. Keep these names
stable: the data, engine, export/upload and pipeline parts are developed in parallel against
them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol, runtime_checkable

from tuneflow_runner.jobspec import JobSpec, Output

# Mirrors packages/jobspec/events.schema.json (test_contracts keeps them identical).
STAGES: tuple[str, ...] = (
    "prepare_data",
    "load_and_train",
    "evaluate",
    "compare",
    "merge",
    "export_gguf",
    "upload",
)
RunStatus = Literal[
    "starting",
    "prepare_data",
    "load_and_train",
    "evaluate",
    "compare",
    "merge",
    "export_gguf",
    "upload",
    "succeeded",
    "failed",
]
FailureCode = Literal[
    "out_of_memory",
    "model_access_denied",
    "model_not_found",
    "download_failed",
    "bad_data",
    "unsupported_config",
    "upload_failed",
    "cancelled",
    "unknown",
]
ArtifactKind = Literal["adapter", "merged", "gguf", "compare", "metrics", "log", "modelfile"]
DataFormat = Literal["chat", "instruction", "preference", "text"]


class RunnerError(Exception):
    """A failure with a known cause. `detail` is technical; the API words it for people."""

    def __init__(self, code: FailureCode, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


@runtime_checkable
class Reporter(Protocol):
    def status(self, status: RunStatus, message: str = "") -> None: ...

    def log(self, line: str, level: Literal["info", "warning", "error"] = "info") -> None: ...

    def metric(self, step: int, **values: float) -> None:
        """e.g. loss, eval_loss, lr, epoch, tokens_per_sec, progress (0..1)."""

    def artifact(
        self,
        kind: ArtifactKind,
        uri: str,
        size_bytes: int | None = None,
        meta: dict | None = None,
    ) -> None: ...

    def failure(self, code: FailureCode, detail: str) -> None: ...


@dataclass
class PreparedData:
    """Training data in canonical JSONL form.

    chat / instruction -> {"messages": [{"role": ..., "content": ...}, ...]}
    preference         -> {"prompt": ..., "chosen": ..., "rejected": ...}
    text               -> {"text": ...}
    """

    format: DataFormat
    train_path: Path
    eval_path: Path | None
    n_train: int
    n_eval: int


@dataclass
class RunContext:
    spec: JobSpec
    workdir: Path
    reporter: Reporter
    dataset: PreparedData | None = None  # set by prepare_data
    adapter_dir: Path | None = None  # set by load_and_train (adapter, or full model for "full")
    model_handle: Any = None  # engine-specific loaded model, reused by evaluate/compare/merge
    engine: Engine | None = None  # set by load_and_train
    merged_dir: Path | None = None  # set by merge
    gguf_files: list[Path] = field(default_factory=list)  # set by export_gguf
    modelfile: Path | None = None  # set by export_gguf
    compare_file: Path | None = None  # set by compare
    compare_questions: list[str] | None = None  # set by prepare_data, checked before training
    metrics: dict[str, float] = field(default_factory=dict)
    skipped: list[str] = field(default_factory=list)  # optional stages that could not finish


@runtime_checkable
class Engine(Protocol):
    name: str

    def supports(self, spec: JobSpec) -> str | None:
        """None when this engine can run the spec, otherwise a reason (-> unsupported_config)."""

    def train(self, ctx: RunContext) -> None:
        """Train; set ctx.adapter_dir and ctx.model_handle."""

    def generate(
        self, ctx: RunContext, prompts: list[str], use_adapter: bool, max_new_tokens: int = 256
    ) -> list[str]:
        """Greedy answers with the chat template; use_adapter=False answers as the base model."""

    def evaluate(self, ctx: RunContext) -> dict[str, float]:
        """{"eval_loss": ...} on the prepared eval split."""

    def merge(self, ctx: RunContext, out_dir: Path) -> Path:
        """Merge the adapter into the base model (fp16) and save it to out_dir."""


@runtime_checkable
class Uploader(Protocol):
    type: str  # "hf_hub" | "gdrive" | "s3" | "local"

    def upload(self, ctx: RunContext, output: Output, files: list[Path]) -> list[str]:
        """Upload files (or folders) and return the URIs to show people."""
