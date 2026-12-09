"""API shapes for datasets, estimates and runs. apps/web/lib/runs-types.ts mirrors this file by hand.

Keep both in step: test_m3_contracts checks the field names of every model below against the TS file.
"""

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field

from tuneflow_api.autopilot import AdvancedSettings, Decision, Effort

# Where a run is, in words the run page can show. The runner's own stages map onto these (STAGE_TO_PHASE).
RunPhase = Literal[
    "queued",  # accepted, waiting for the worker
    "provisioning",  # finding and renting a GPU
    "preempted",  # interruptible GPU was taken back; resuming on another one
    "booting",  # GPU rented, runner starting (downloading the model, etc.)
    "training",
    "checking",  # evaluate + before/after compare
    "exporting",  # merge + GGUF
    "saving",  # uploads
    "ready",
    "failed",
    "cancelled",
]
ACTIVE_PHASES: frozenset[str] = frozenset(
    {"queued", "provisioning", "preempted", "booting", "training", "checking", "exporting", "saving"}
)
FINAL_PHASES: frozenset[str] = frozenset({"ready", "failed", "cancelled"})

# Runner status values (events.schema.json RunStatus) -> RunPhase.
STAGE_TO_PHASE: dict[str, str] = {
    "starting": "booting",
    "prepare_data": "training",
    "load_and_train": "training",
    "evaluate": "checking",
    "compare": "checking",
    "merge": "exporting",
    "export_gguf": "exporting",
    "upload": "saving",
    "succeeded": "ready",
    "failed": "failed",
}

DataFormat = Literal["chat", "instruction", "preference", "text"]

class ModelCard(BaseModel):
    """One base model people can pick ("Choose a brain")."""

    id: str  # stable id, e.g. "llama-3.2-3b"
    label: str  # e.g. "Small & cheap"
    hint: str  # one plain sentence
    hf_id: str  # Hugging Face repo id the runner loads
    size_b: float  # parameters, billions
    min_vram_gb: float  # for QLoRA training at the default sequence length
    license: str

class DatasetOut(BaseModel):
    id: str
    filename: str
    format: DataFormat
    n_examples: int
    n_tokens: int
    created_at: datetime | None = None  # shown next to the name in training-file pickers

    @classmethod
    def of(cls, ds) -> "DatasetOut":
        made = ds.created_at
        if made is not None and made.tzinfo is None:
            made = made.replace(tzinfo=UTC)  # SQLite gives back naive UTC times
        return cls(id=ds.id, filename=ds.filename, format=ds.format, n_examples=ds.n_examples, n_tokens=ds.n_tokens,
                   created_at=made)

class RunChoices(BaseModel):
    """What a person chose for a training (the simple form or the canvas). Autopilot fills in everything left Auto."""

    dataset_id: str
    model_id: str  # a catalog id, or "auto" (Autopilot picks)
    effort: Effort = "standard"
    style: Literal["facts", "preference"] = "facts"
    speed: Literal["cheapest", "balanced", "fastest"] = "cheapest"
    advanced: AdvancedSettings = Field(default_factory=AdvancedSettings)
    gguf_quant: Literal["q4_k_m", "q5_k_m", "q8_0"] | None = None  # None = the team default from Settings
    compare: bool = True  # answer the test questions before and after, when the data has some

class EstimateRequest(RunChoices):
    max_spend_usd: float | None = Field(default=None, gt=0)  # the cap the person set, so Autopilot can fit the budget; None = team limit

class Estimate(BaseModel):
    gpu_name: str  # e.g. "RTX 4090"
    dph_usd: float  # GPU price per hour
    hours: float  # expected wall time, rental included
    usd: float  # expected total cost
    usd_high: float  # a pessimistic total; the run's spend cap must be at least this to start
    explanations: list[str]  # one plain sentence per choice, e.g. "Using a 24 GB GPU because ..."
    fits_run_cap: bool  # usd_high <= the team's "most one run may spend"
    remaining_budget_usd: float  # this person's monthly budget left before this run
    fits_monthly_budget: bool  # usd_high <= remaining_budget_usd
    decision: Decision | None = None  # what Autopilot chose (model, method, settings); None for old clients
    interruptible: bool = False  # True when the best offer is a cheaper interruptible (bid) machine
    savings_usd: float | None = None  # estimated dollar saving vs the best regular offer, if any

class NewRun(RunChoices):
    name: str = Field(min_length=1, max_length=100)
    max_spend_usd: float = Field(gt=0)  # this run's cap; at most the team's per-run limit
    hf_repo: str | None = None  # "owner/name": save the result to Hugging Face (needs the HF token in Settings)

class RunFailure(BaseModel):
    code: str  # ErrorCode (runs/errors.py)
    title: str  # plain, e.g. "The GPU ran out of memory"
    message: str  # plain sentence: what happened and what to do
    detail: str | None = None  # technical detail; admins only, None for members

class ArtifactOut(BaseModel):
    kind: str  # adapter | merged | gguf | compare | metrics | log | modelfile
    uri: str
    size_bytes: int | None = None
    meta: dict = {}

class MetricPoint(BaseModel):
    step: int
    loss: float | None = None
    eval_loss: float | None = None

class RunSummary(BaseModel):
    id: str
    name: str
    status: RunPhase
    model_id: str
    model_label: str
    owner_name: str
    created_at: datetime
    finished_at: datetime | None = None
    spent_usd: float
    cost_cap_usd: float
    progress: float | None = None  # 0..1 while training

class RunDetail(RunSummary):
    stage: str | None = None
    effort: Effort
    dataset_name: str | None = None
    gpu_name: str | None = None
    dph_usd: float | None = None
    eta_seconds: int | None = None
    started_at: datetime | None = None
    estimate: Estimate | None = None
    failure: RunFailure | None = None
    artifacts: list[ArtifactOut] = []
    metrics: list[MetricPoint] = []
    hf_repo: str | None = None
    can_cancel: bool
    # Parts that could not be made although the run succeeded (from the runner's "skipped: ..." message),
    # e.g. ["export_gguf"]. The run page words them plainly.
    skipped: list[str] = []
    # M5: the project it was started from (None from the simple form, or once that project is deleted) and
    # Autopilot's stored decision (None for trainings made before M5). Shown under "Show technical details".
    project_id: str | None = None
    project_name: str | None = None
    decision: Decision | None = None
    preemption_count: int = 0
    max_preemptions: int = 3

class RunEventOut(BaseModel):
    """A stored runner event for "Show technical details" (log lines are already redacted by the runner)."""

    seq: int
    ts: datetime
    kind: str  # status | log | metric | artifact | failure | heartbeat
    data: dict
