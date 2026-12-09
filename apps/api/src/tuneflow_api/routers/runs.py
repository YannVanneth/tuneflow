"""Start, list, watch and stop training runs. Members see only their own runs; admins see all."""

import logging
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import select, update

from tuneflow_api.auth import CurrentUser, DbSession, Settings
from tuneflow_api.core import config
from tuneflow_api.models import Run, RunEvent, User
from tuneflow_api.routers.estimates import Vast
from tuneflow_api.runs.create import Enqueue, RunRefused, create_run_for
from tuneflow_api.runs.lifecycle import available_budget_usd
from tuneflow_api.runs.schemas import ACTIVE_PHASES, NewRun, RunDetail, RunEventOut, RunSummary
from tuneflow_api.runs.views import event_out, run_detail, run_summary, visible_to

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/runs", tags=["runs"])

NOT_FOUND = "We couldn't find that training."


def get_enqueue(request: Request) -> Enqueue:
    """Queue a worker job (start_run, cancel_run, teardown_run) for a run. Tests override this.
    In GPU demo mode the API runs the job itself (runs/demo.py), so a demo needs no worker."""
    demo = getattr(request.app.state, "demo", None)
    if demo is not None:
        return demo.enqueue

    async def enqueue(function: str, run_id: str) -> None:
        pool = getattr(request.app.state, "arq_pool", None)
        if pool is None:
            from arq import create_pool
            from arq.connections import RedisSettings

            pool = await create_pool(RedisSettings.from_dsn(config.DEFAULT_REDIS_URL))
            request.app.state.arq_pool = pool
        await pool.enqueue_job(function, run_id)

    return enqueue


EnqueueDep = Annotated[Enqueue, Depends(get_enqueue)]


def get_visible_run(db, user: User, run_id: str) -> Run:
    run = db.get(Run, run_id)
    if run is None or (user.role != "admin" and run.user_id != user.id):
        raise HTTPException(404, NOT_FOUND)
    return run


@router.post("", status_code=201, response_model=RunDetail)
async def create_run(body: NewRun, user: CurrentUser, db: DbSession, settings: Settings, enqueue: EnqueueDep,
                     vast: Vast):
    try:
        run = await create_run_for(db, user, settings, enqueue, body, vast=vast)
    except RunRefused as exc:
        raise HTTPException(exc.status, exc.message) from None
    return run_detail(db, run, is_admin=user.role == "admin")


class RunLimits(BaseModel):
    run_max_spend_usd: float  # the team's "most one training may spend"
    remaining_budget_usd: float  # this person's monthly budget left, other active runs' caps held back
    demo_gpu: bool  # GPU demo mode: no real GPU is rented and nothing is charged


@router.get("/limits", response_model=RunLimits)
def run_limits(user: CurrentUser, db: DbSession, settings: Settings) -> RunLimits:
    """The limits a new training must fit, for everyone signed in (GET /api/settings is admin-only)."""
    return RunLimits(run_max_spend_usd=float(settings.get("defaults.run_max_spend_usd")),
                     remaining_budget_usd=available_budget_usd(db, user), demo_gpu=config.DEMO_GPU)


# The status filter of the trainings list, in the words the page uses.
StatusFilter = Literal["all", "running", "done", "failed", "stopped"]
STATUS_GROUPS: dict[str, list[str]] = {
    "running": list(ACTIVE_PHASES), "done": ["ready"], "failed": ["failed"], "stopped": ["cancelled"],
}


@router.get("", response_model=list[RunSummary])
def list_runs(user: CurrentUser, db: DbSession,
              limit: Annotated[int | None, Query(ge=1, le=200)] = None,
              offset: Annotated[int, Query(ge=0)] = 0,
              status: StatusFilter = "all"):
    """Newest first. Without parameters: every training (the old behaviour). The page asks for 20 at a time."""
    q = select(Run).order_by(Run.created_at.desc(), Run.id.desc())
    if user.role != "admin":
        q = q.where(Run.user_id == user.id)
    if status != "all":
        q = q.where(Run.status.in_(STATUS_GROUPS[status]))
    if offset:
        q = q.offset(offset)
    if limit is not None:
        q = q.limit(limit)
    return [run_summary(db, r) for r in db.scalars(q)]


@router.get("/{run_id}", response_model=RunDetail)
def get_run(run_id: str, user: CurrentUser, db: DbSession):
    return run_detail(db, get_visible_run(db, user, run_id), is_admin=user.role == "admin")


@router.post("/{run_id}/cancel", response_model=RunDetail)
async def cancel_run(run_id: str, user: CurrentUser, db: DbSession, enqueue: EnqueueDep):
    run = get_visible_run(db, user, run_id)
    is_admin = user.role == "admin"
    if run.status not in ACTIVE_PHASES or run.cancel_requested:
        return run_detail(db, run, is_admin=is_admin)
    # Not picked up by the worker yet: no machine exists, so stop it right here.
    stopped = db.execute(
        update(Run).where(Run.id == run.id, Run.status == "queued")
        .values(status="cancelled", cancel_requested=True, finished_at=datetime.now(UTC))
    ).rowcount
    db.commit()
    db.refresh(run)
    if not stopped:
        run.cancel_requested = True
        db.commit()
        try:
            await enqueue("cancel_run", run.id)
        except Exception as exc:  # noqa: BLE001 - the watchdog finishes the cancel within a minute
            log.warning("could not queue cancel for %s: %s", run.id, exc)
    return run_detail(db, run, is_admin=is_admin)


@router.get("/{run_id}/events", response_model=list[RunEventOut])
def list_events(
    run_id: str,
    user: CurrentUser,
    db: DbSession,
    after: Annotated[int, Query()] = -1,
    limit: Annotated[int, Query(ge=1, le=200)] = 200,
):
    run = get_visible_run(db, user, run_id)
    is_admin = user.role == "admin"
    # Some events are hidden from members, so read on until the page is full: a page that came back empty
    # only because its events were hidden would stop the run page's `after=` polling for good.
    out: list[RunEventOut] = []
    while len(out) < limit:
        rows = db.scalars(
            select(RunEvent).where(RunEvent.run_id == run.id, RunEvent.seq > after, RunEvent.kind != "heartbeat")
            .order_by(RunEvent.seq).limit(limit)
        ).all()
        if not rows:
            break
        out += [event_out(r, is_admin=is_admin) for r in rows if visible_to(r, is_admin=is_admin)]
        after = rows[-1].seq
    return out[:limit]
