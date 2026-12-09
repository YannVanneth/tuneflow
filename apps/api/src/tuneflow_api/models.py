from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from tuneflow_api.db import Base


def _now() -> datetime:
    return datetime.now(UTC)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="member")  # admin | member
    monthly_budget_usd: Mapped[float] = mapped_column(Float, default=20.0)
    language: Mapped[str] = mapped_column(String(5), default="en")  # en | km
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AppSetting(Base):
    """One configurable value. Secrets are stored only as Fernet ciphertext."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON-encoded, non-secret
    ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_secret: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


# --- M3: training runs on rented GPUs -------------------------------------------------------------
# Tables are new (no columns changed), so create_all still covers them; Alembic arrives with the first
# change to an existing table (issue #7).


class Dataset(Base):
    """A ready-made training file someone uploaded (M3). M4 adds datasets built from documents."""

    __tablename__ = "datasets"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # "ds_" + hex
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    path: Mapped[str] = mapped_column(String(500))  # under <data dir>/datasets/
    format: Mapped[str] = mapped_column(String(20))  # chat | instruction | preference | text
    n_examples: Mapped[int] = mapped_column(Integer)
    n_tokens: Mapped[int] = mapped_column(Integer)  # rough estimate (estimator.count_tokens)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Run(Base):
    __tablename__ = "runs"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # "run_" + hex
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    dataset_id: Mapped[str | None] = mapped_column(ForeignKey("datasets.id"), nullable=True)
    model_id: Mapped[str] = mapped_column(String(100))  # ModelCard.id
    effort: Mapped[str] = mapped_column(String(20), default="standard")
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)  # RunPhase
    stage: Mapped[str | None] = mapped_column(String(30), nullable=True)  # last runner stage
    jobspec_json: Mapped[str] = mapped_column(Text, default="{}")
    estimate_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    cost_cap_usd: Mapped[float] = mapped_column(Float)
    spent_usd: Mapped[float] = mapped_column(Float, default=0.0)
    gpu_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    dph_usd: Mapped[float | None] = mapped_column(Float, nullable=True)  # price per hour of the rented GPU
    progress: Mapped[float | None] = mapped_column(Float, nullable=True)  # 0..1
    eta_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    failure_code: Mapped[str | None] = mapped_column(String(40), nullable=True)  # ErrorCode
    failure_detail: Mapped[str | None] = mapped_column(Text, nullable=True)  # technical, admins only
    hf_repo: Mapped[str | None] = mapped_column(String(200), nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # GPU rented
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Instance(Base):
    """One rented Vast.ai machine. Every row must end destroyed (or destroy_failed and retried)."""

    __tablename__ = "instances"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    vast_id: Mapped[int] = mapped_column(Integer, unique=True)
    offer_id: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(100))  # "tuneflow-<install id>-<run id>", used by the orphan sweep
    status: Mapped[str] = mapped_column(String(20), default="creating")  # creating|running|destroyed|destroy_failed
    dph_usd: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    destroyed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RunCharge(Base):
    """One-off charges of a run, known when its machine is rented: Vast's per-GB internet charges for the
    downloads and uploads (estimated, on the safe side). Counted in the run's spend from the start. A table
    of its own because columns can't be added to `runs` before Alembic arrives (issue #7)."""

    __tablename__ = "run_charges"
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), primary_key=True)
    transfer_usd: Mapped[float] = mapped_column(Float, default=0.0)


class RunPreemption(Base):
    """Preemption and resume state for a run on cheaper interruptible GPUs. A table of its own because
    columns can't be added to `runs` before Alembic arrives (issue #7)."""

    __tablename__ = "run_preemptions"
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), primary_key=True)
    preemptions: Mapped[int] = mapped_column(Integer, default=0)
    current_interruptible: Mapped[bool] = mapped_column(Boolean, default=False)
    prior_spent_usd: Mapped[float] = mapped_column(Float, default=0.0)
    preempted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class HfRepo(Base):
    """A Hugging Face repository this app claimed for one person (hf_repos.py): only they may save to it."""

    __tablename__ = "hf_repos"
    repo_id: Mapped[str] = mapped_column(String(200), primary_key=True)  # "owner/name", lower case
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class RunEvent(Base):
    """A runner event as received (packages/jobspec/events.schema.json), kept for the run page."""

    __tablename__ = "run_events"
    __table_args__ = (UniqueConstraint("run_id", "seq"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(20))
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    data_json: Mapped[str] = mapped_column(Text)


class Artifact(Base):
    __tablename__ = "artifacts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # ArtifactKind
    uri: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    meta_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


# --- M4: making training examples from people's own files ------------------------------------------


class DatasetBuild(Base):
    """A training set being made from someone's documents (sources → chunks → examples → export)."""

    __tablename__ = "dataset_builds"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # "bld_" + hex
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    goal: Mapped[str] = mapped_column(String(30))  # GoalId
    status: Mapped[str] = mapped_column(String(20), default="draft")  # BuildStatus
    target_examples: Mapped[int | None] = mapped_column(Integer, nullable=True)
    progress: Mapped[float | None] = mapped_column(Float, nullable=True)  # 0..1 while generating
    gen_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)  # LLM spend so far
    error_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)  # technical, admins only
    dataset_id: Mapped[str | None] = mapped_column(ForeignKey("datasets.id"), nullable=True)  # after export
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class BuildBudgetHold(Base):
    """Money held back from the monthly budget while a build's examples are being made: its spending cap. It
    counts only while the build is `generating` (what was really spent is then in gen_cost_usd). A new table
    rather than a column on dataset_builds, so create_all still covers existing databases."""

    __tablename__ = "build_budget_holds"
    build_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    usd: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class LlmSpend(Base):
    """Every amount paid to the AI provider for making examples, kept even when its build is deleted: the
    monthly budget counts AI spend from here, by when it was spent. build_id is not a foreign key, so deleting
    a build leaves its spend in place. A new table, so create_all covers existing databases."""

    __tablename__ = "llm_spend"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    build_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    usd: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)


class BuildSource(Base):
    """One uploaded file or web page of a build."""

    __tablename__ = "build_sources"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # "src_" + hex
    build_id: Mapped[str] = mapped_column(ForeignKey("dataset_builds.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # file | url
    name: Mapped[str] = mapped_column(String(500))  # file name or URL
    path: Mapped[str | None] = mapped_column(String(500), nullable=True)  # stored original under <data>/builds/
    status: Mapped[str] = mapped_column(String(20), default="pending")  # SourceStatus
    n_pages: Mapped[int | None] = mapped_column(Integer, nullable=True)
    n_chars: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)  # plain sentence for people
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class BuildChunk(Base):
    """A piece of extracted text (about 1-2k tokens) that examples are generated from."""

    __tablename__ = "build_chunks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    build_id: Mapped[str] = mapped_column(ForeignKey("dataset_builds.id"), index=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("build_sources.id"), index=True)
    idx: Mapped[int] = mapped_column(Integer)  # order within the source
    heading: Mapped[str | None] = mapped_column(String(500), nullable=True)
    text: Mapped[str] = mapped_column(Text)
    n_tokens: Mapped[int] = mapped_column(Integer)


class BuildExample(Base):
    __tablename__ = "build_examples"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    build_id: Mapped[str] = mapped_column(ForeignKey("dataset_builds.id"), index=True)
    chunk_id: Mapped[int | None] = mapped_column(ForeignKey("build_chunks.id"), nullable=True)
    messages_json: Mapped[str] = mapped_column(Text)  # [{"role": ..., "content": ...}]
    rating: Mapped[int] = mapped_column(Integer, default=0)  # -1 thumbs down, 0 none, 1 thumbs up
    is_test: Mapped[bool] = mapped_column(Boolean, default=False)  # held out for the before/after compare
    origin: Mapped[str] = mapped_column(String(20), default="generated")  # generated | edited | manual
    issues_json: Mapped[str] = mapped_column(Text, default="[]")  # IssueCode list from the quality filter
    deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


# --- M5: projects on the canvas, and the choices each training was started with ---------------------------


class Workflow(Base):
    """A project: one canvas graph (nodes + edges) a person edits and starts trainings from."""

    __tablename__ = "workflows"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # "wf_" + hex
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    template_id: Mapped[str] = mapped_column(String(30))  # TemplateId it started from
    graph_json: Mapped[str] = mapped_column(Text)  # workflows.schemas.Graph
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class WorkflowRun(Base):
    """Which project a training was started from, with the graph exactly as it was then."""

    __tablename__ = "workflow_runs"
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), primary_key=True)
    workflow_id: Mapped[str] = mapped_column(String(40), index=True)  # no FK: deleting a project keeps its runs
    graph_json: Mapped[str] = mapped_column(Text)


class RunSettings(Base):
    """A training's choices (runs.schemas.RunChoices) and Autopilot's decision at start, used for the whole run."""

    __tablename__ = "run_settings"
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), primary_key=True)
    choices_json: Mapped[str] = mapped_column(Text)
    decision_json: Mapped[str] = mapped_column(Text)  # autopilot.Decision


# --- M6: "Tell me when done" notifications ----------------------------------------------------------------


class NotifyPref(Base):
    """How one person wants to hear that a training finished or failed. Target is stored only as Fernet ciphertext."""

    __tablename__ = "notify_prefs"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    channel: Mapped[str] = mapped_column(String(20), default="none")  # none | discord | telegram | webhook
    target_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)
    on_done: Mapped[bool] = mapped_column(Boolean, default=True)
    on_failed: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


# --- M6: before/after compare answers and votes -----------------------------------------------------------


class RunCompareRow(Base):
    """One held-out test question answered before and after training, with an optional preference vote."""

    __tablename__ = "run_compare_rows"
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), primary_key=True)
    idx: Mapped[int] = mapped_column(Integer, primary_key=True)
    question: Mapped[str] = mapped_column(Text)
    before: Mapped[str] = mapped_column(Text)
    after: Mapped[str] = mapped_column(Text)
    vote: Mapped[str | None] = mapped_column(String(10), nullable=True, default=None)  # before | after | same


# --- M6/M7: browser chat playground (CPU GGUF and short-lived GPU sessions) -------------------------------


class PlaygroundSession(Base):
    """One chat session for a finished run. CPU sessions are free and one-at-a-time per server; GPU sessions
    rent a short-lived Vast.ai machine (<= 15 min), count toward the owner's monthly budget, and must always
    be torn down. Backend URL and bearer token stay server-side and are never returned to the browser."""

    __tablename__ = "playground_sessions"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # "pg_" + hex
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    mode: Mapped[str] = mapped_column(String(10))  # cpu | gpu
    status: Mapped[str] = mapped_column(String(20), default="starting", index=True)  # starting|ready|stopped|failed|destroy_failed
    model_name: Mapped[str | None] = mapped_column(String(255), nullable=True)  # model id sent to llama/vLLM
    backend_url: Mapped[str | None] = mapped_column(Text, nullable=True)  # server-side only, never exposed
    backend_token_ciphertext: Mapped[str | None] = mapped_column(Text, nullable=True)  # Fernet ciphertext
    vast_instance_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    label: Mapped[str | None] = mapped_column(String(100), nullable=True)  # "tuneflow-<install>-pg_<hex>"
    gpu_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    dph_usd: Mapped[float] = mapped_column(Float, default=0.0)
    max_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    spent_usd: Mapped[float] = mapped_column(Float, default=0.0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
