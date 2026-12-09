"""Start, list, watch and stop training runs. Members see only their own runs; admins see all."""

import logging
import secrets
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import select, update

from tuneflow_api.auth import CurrentUser, DbSession, Settings
from tuneflow_api.core import config
from tuneflow_api.estimator.catalog import get_model
from tuneflow_api.hf_repos import RepoRefused, claim_repo
from tuneflow_api.models import Dataset, Run, RunEvent, User
from tuneflow_api.runs.errors import describe
from tuneflow_api.runs.lifecycle import available_budget_usd, finalize
from tuneflow_api.runs.schemas import ACTIVE_PHASES, NewRun, RunDetail, RunEventOut, RunSummary
from tuneflow_api.runs.views import event_out, run_detail, run_summary, visible_to

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/runs", tags=["runs"])

Enqueue = Callable[[str, str], Awaitable[None]]
NOT_FOUND = "We couldn't find that training."
WORKER_DOWN = "The app's background worker isn't reachable right now. Wait a minute and try again."
NO_DESTINATION = "Choose where to save your trained AI before starting."
HF_NOT_SET_UP = "Saving to Hugging Face is not set up yet. Ask your admin to connect it in Settings."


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


def money(usd: float) -> str:
    return f"${usd:,.2f}"


def get_visible_run(db, user: User, run_id: str) -> Run:
    run = db.get(Run, run_id)
    if run is None or (user.role != "admin" and run.user_id != user.id):
        raise HTTPException(404, NOT_FOUND)
    return run


@router.post("", status_code=201, response_model=RunDetail)
async def create_run(body: NewRun, user: CurrentUser, db: DbSession, settings: Settings, enqueue: EnqueueDep):
    if not settings.get("vast.api_key") and not config.DEMO_GPU:
        raise HTTPException(400, describe("vast_not_connected").message)
    dataset = db.get(Dataset, body.dataset_id)
    if dataset is None or dataset.user_id != user.id:
        raise HTTPException(400, "We couldn't find that training file. Upload it again and try once more.")
    if get_model(body.model_id) is None:
        raise HTTPException(400, "That model isn't available. Pick one of the offered models.")
    # A run that saves nowhere is paid for and then thrown away with the machine. (Demo mode rents and
    # charges nothing, so a demo may run without a destination.)
    if not body.hf_repo and not config.DEMO_GPU:
        raise HTTPException(400, NO_DESTINATION)
    hf_token = settings.get("huggingface.fallback_token")
    if body.hf_repo and not hf_token:
        raise HTTPException(400, HF_NOT_SET_UP)
    team_cap = float(settings.get("defaults.run_max_spend_usd"))
    if body.max_spend_usd > team_cap + 1e-9:
        raise HTTPException(400, f"The spending limit can be at most {money(team_cap)} for one training. "
                                 "Lower it and try again.")
    available = available_budget_usd(db, user)
    if body.max_spend_usd > available + 1e-9:
        raise HTTPException(400, f"This training could spend up to {money(body.max_spend_usd)}, but only "
                                 f"{money(available)} of your monthly budget is free. Lower the spending limit "
                                 "or ask your admin to raise your budget.")

    if body.hf_repo and not config.DEMO_GPU:  # a demo uploads nothing
        # The team token reaches many repositories: never let one person overwrite someone else's.
        try:
            await claim_repo(db, user, body.hf_repo.strip(), hf_token)
        except RepoRefused as exc:
            raise HTTPException(400, str(exc)) from None

    run = Run(id="run_" + secrets.token_hex(8), user_id=user.id, name=body.name.strip() or "Training",
              dataset_id=dataset.id, model_id=body.model_id, effort=body.effort, status="queued",
              cost_cap_usd=body.max_spend_usd, hf_repo=(body.hf_repo or "").strip() or None)
    db.add(run)
    db.commit()
    try:
        await enqueue("start_run", run.id)
    except Exception as exc:  # noqa: BLE001 - Redis down: don't leave a run that will never start
        log.warning("could not queue run %s: %s", run.id, exc)
        finalize(db, run, "failed", "unknown", f"could not queue the job: {type(exc).__name__}")
        raise HTTPException(503, WORKER_DOWN) from None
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


@router.get("", response_model=list[RunSummary])
def list_runs(user: CurrentUser, db: DbSession):
    q = select(Run).order_by(Run.created_at.desc(), Run.id.desc())
    if user.role != "admin":
        q = q.where(Run.user_id == user.id)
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
