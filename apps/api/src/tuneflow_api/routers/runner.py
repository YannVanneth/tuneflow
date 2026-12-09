"""Routes the rented GPU calls (reachable through the tunnel, see tunnel_gate.py). Each is guarded by its own
purpose-bound run token (runs/tokens.py), compared in constant time: the events token only works for events,
the data token only for the training file, and the file is refused once the run has ended."""

import logging
from datetime import UTC, datetime, timedelta
from json import JSONDecodeError

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import delete

from tuneflow_api.auth import DbSession
from tuneflow_api.events import RunnerEvent
from tuneflow_api.models import Dataset, Run, RunCompareRow
from tuneflow_api.routers.runs import EnqueueDep
from tuneflow_api.runs.jobspec_compiler import questions_path
from tuneflow_api.runs.lifecycle import record_events
from tuneflow_api.runs.schemas import ACTIVE_PHASES
from tuneflow_api.runs.tokens import Purpose, check_run_token

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/runner/runs", tags=["runner"])

MAX_BATCH = 1000
MAX_COMPARE_ROWS = 200
MAX_COMPARE_CHARS = 8_000
COMPARE_GRACE = timedelta(minutes=5)
UNAUTHORIZED = "This run token is not valid."


class CompareRowIn(BaseModel):
    question: str = Field(max_length=MAX_COMPARE_CHARS)
    before: str = Field(max_length=MAX_COMPARE_CHARS)
    after: str = Field(max_length=MAX_COMPARE_CHARS)


class CompareUploadIn(BaseModel):
    rows: list[CompareRowIn] = Field(max_length=MAX_COMPARE_ROWS)


def _authorized_run(request: Request, db, run_id: str, token: str | None, purpose: Purpose) -> Run:
    if not check_run_token(request.app.state.keys.hmac_key, run_id, token, purpose):
        raise HTTPException(401, UNAUTHORIZED)
    run = db.get(Run, run_id)
    if run is None:
        raise HTTPException(401, UNAUTHORIZED)
    return run


def _bearer(request: Request) -> str | None:
    scheme, _, value = request.headers.get("authorization", "").partition(" ")
    return value.strip() if scheme.lower() == "bearer" else None


@router.post("/{run_id}/events")
async def receive_events(run_id: str, request: Request, db: DbSession, enqueue: EnqueueDep):
    run = _authorized_run(request, db, run_id, _bearer(request), "events")
    if _past_compare_grace(run):
        raise HTTPException(409, "This training has already ended.")
    try:
        body = await request.json()
        raw = body["events"]
        if not isinstance(raw, list) or len(raw) > MAX_BATCH:
            raise ValueError("events must be a list of at most 1000")
        events = [RunnerEvent.model_validate(e).root.model_dump(mode="json") for e in raw]
    except (JSONDecodeError, KeyError, TypeError, ValueError, ValidationError):
        raise HTTPException(422, "The events are not in the expected format.") from None
    if any(e["run_id"] != run_id for e in events):
        raise HTTPException(400, "These events belong to another run.")

    if record_events(db, run, events):
        try:
            await enqueue("teardown_run", run_id)
        except Exception as exc:  # noqa: BLE001 - the watchdog shuts the machine down within a minute
            log.warning("could not queue teardown for %s: %s", run_id, exc)
    return {"ok": True}


@router.get("/{run_id}/data")
def download_data(run_id: str, request: Request, db: DbSession, token: str | None = None):
    run = _authorized_run(request, db, run_id, token, "data")
    dataset = db.get(Dataset, run.dataset_id) if run.dataset_id else None
    if run.status not in ACTIVE_PHASES or dataset is None:
        raise HTTPException(404, "Not found.")
    return FileResponse(dataset.path, media_type="application/jsonl", filename=f"{dataset.id}.jsonl")


@router.get("/{run_id}/data/questions")
def download_questions(run_id: str, request: Request, db: DbSession, token: str | None = None):
    """The test questions for the before/after compare: same data token and rules as the training file."""
    run = _authorized_run(request, db, run_id, token, "data")
    dataset = db.get(Dataset, run.dataset_id) if run.dataset_id else None
    if run.status not in ACTIVE_PHASES or dataset is None or not questions_path(dataset).is_file():
        raise HTTPException(404, "Not found.")
    return FileResponse(questions_path(dataset), media_type="application/jsonl",
                        filename=f"{dataset.id}.questions.jsonl")


def _past_compare_grace(run: Run) -> bool:
    if run.status in ACTIVE_PHASES:
        return False
    if run.finished_at is None:
        return True
    finished = run.finished_at if run.finished_at.tzinfo else run.finished_at.replace(tzinfo=UTC)
    return datetime.now(UTC) - finished > COMPARE_GRACE


@router.post("/{run_id}/compare")
async def upload_compare(run_id: str, request: Request, db: DbSession):
    """Receive before/after compare answers from the runner (events token, idempotent replace)."""
    run = _authorized_run(request, db, run_id, _bearer(request), "events")
    if _past_compare_grace(run):
        raise HTTPException(409, "This training has already ended.")
    try:
        payload = CompareUploadIn.model_validate(await request.json())
    except (JSONDecodeError, ValidationError):
        raise HTTPException(422, "The compare answers are not in the expected format.") from None

    db.execute(delete(RunCompareRow).where(RunCompareRow.run_id == run.id))
    for idx, row in enumerate(payload.rows):
        db.add(RunCompareRow(
            run_id=run.id, idx=idx, question=row.question, before=row.before, after=row.after,
        ))
    db.commit()
    return {"ok": True, "count": len(payload.rows)}
