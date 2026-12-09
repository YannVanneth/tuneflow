"""Run rows -> the API shapes in runs/schemas.py."""

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from tuneflow_api.autopilot import Decision
from tuneflow_api.estimator.catalog import get_model
from tuneflow_api.models import (
    Artifact,
    Dataset,
    Run,
    RunEvent,
    RunPreemption,
    RunSettings,
    User,
    Workflow,
    WorkflowRun,
)
from tuneflow_api.runs.errors import describe
from tuneflow_api.runs.schemas import (
    ACTIVE_PHASES,
    ArtifactOut,
    Estimate,
    MetricPoint,
    RunDetail,
    RunEventOut,
    RunSummary,
)


def _model_label(model_id: str) -> str:
    model = get_model(model_id)
    return model.label if model else model_id


def _owner_name(db: Session, run: Run) -> str:
    owner = db.get(User, run.user_id)
    return (owner.name or owner.email) if owner else ""


def run_summary(db: Session, run: Run) -> RunSummary:
    return RunSummary(
        id=run.id,
        name=run.name,
        status=run.status,
        model_id=run.model_id,
        model_label=_model_label(run.model_id),
        owner_name=_owner_name(db, run),
        created_at=run.created_at,
        finished_at=run.finished_at,
        spent_usd=round(run.spent_usd or 0.0, 4),
        cost_cap_usd=run.cost_cap_usd,
        progress=run.progress,
    )


def _metrics(db: Session, run_id: str) -> list[MetricPoint]:
    rows = db.scalars(
        select(RunEvent).where(RunEvent.run_id == run_id, RunEvent.kind == "metric").order_by(RunEvent.seq)
    )
    points = []
    for row in rows:
        data = json.loads(row.data_json)
        values = data.get("values") or {}
        if "loss" not in values and "eval_loss" not in values:
            continue
        points.append(MetricPoint(step=int(data.get("step", 0)), loss=values.get("loss"),
                                  eval_loss=values.get("eval_loss")))
    return points


SKIPPED_PREFIX = "skipped:"


def _skipped(db: Session, run_id: str) -> list[str]:
    """Stages the runner could not do although the run succeeded: its final status message reads
    "skipped: merge, export_gguf" (runner/pipeline.py)."""
    rows = db.scalars(
        select(RunEvent).where(RunEvent.run_id == run_id, RunEvent.kind == "status",
                               RunEvent.data_json.contains('"succeeded"')).order_by(RunEvent.seq.desc())
    )
    for row in rows:
        data = json.loads(row.data_json)
        if data.get("status") != "succeeded":
            continue
        message = str(data.get("message") or "").strip()
        if not message.startswith(SKIPPED_PREFIX):
            return []
        return [part.strip() for part in message[len(SKIPPED_PREFIX):].split(",") if part.strip()]
    return []


def run_detail(db: Session, run: Run, *, is_admin: bool) -> RunDetail:
    dataset = db.get(Dataset, run.dataset_id) if run.dataset_id else None
    artifacts = db.scalars(select(Artifact).where(Artifact.run_id == run.id).order_by(Artifact.id))
    link = db.get(WorkflowRun, run.id)
    project = db.get(Workflow, link.workflow_id) if link else None
    settings = db.get(RunSettings, run.id)
    prep = db.get(RunPreemption, run.id)
    return RunDetail(
        **run_summary(db, run).model_dump(),
        stage=run.stage,
        effort=run.effort,
        dataset_name=dataset.filename if dataset else None,
        gpu_name=run.gpu_name,
        dph_usd=run.dph_usd,
        eta_seconds=run.eta_seconds,
        started_at=run.started_at,
        estimate=Estimate.model_validate_json(run.estimate_json) if run.estimate_json else None,
        failure=describe(run.failure_code, run.failure_detail, is_admin=is_admin) if run.failure_code else None,
        artifacts=[
            ArtifactOut(kind=a.kind, uri=a.uri, size_bytes=a.size_bytes, meta=json.loads(a.meta_json or "{}"))
            for a in artifacts
        ],
        metrics=_metrics(db, run.id),
        hf_repo=run.hf_repo,
        can_cancel=run.status in ACTIVE_PHASES and not run.cancel_requested,
        skipped=_skipped(db, run.id),
        project_id=project.id if project else None,
        project_name=project.name if project else None,
        decision=Decision.model_validate_json(settings.decision_json) if settings else None,
        preemption_count=prep.preemptions if prep else 0,
        max_preemptions=3,
    )


TRACEBACK_START = "Traceback (most recent call last)"
TRACEBACK_FRAME = '  File "'


def _looks_like_traceback(line: str) -> bool:
    return TRACEBACK_START in line or any(part.startswith(TRACEBACK_FRAME) for part in line.splitlines())


def visible_to(row: RunEvent, *, is_admin: bool) -> bool:
    """Members see the plain story of their run; error log lines and Python tracebacks are for admins (the
    run's failure already says what happened in plain words)."""
    if is_admin or row.kind != "log":
        return True
    data = json.loads(row.data_json)
    if data.get("level") == "error":
        return False
    return not _looks_like_traceback(str(data.get("line") or ""))


def event_out(row: RunEvent, *, is_admin: bool) -> RunEventOut:
    """A failure's technical detail is for admins only, as in run_detail."""
    data = json.loads(row.data_json)
    if row.kind == "failure" and not is_admin:
        data.pop("detail", None)
    return RunEventOut(seq=row.seq, ts=row.ts, kind=row.kind, data=data)
