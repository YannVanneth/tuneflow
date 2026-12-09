"""Price, make, review and export training examples of a build. Members see only their own builds; admins
see all. The build and source routes are in routers/builds.py."""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response
from sqlalchemy import func, select
from starlette.concurrency import run_in_threadpool

from tuneflow_api.auth import CurrentUser, DbSession, Settings
from tuneflow_api.builds import generate
from tuneflow_api.builds.errors import BUILD_ERRORS
from tuneflow_api.builds.estimate import call_usd, make_estimate
from tuneflow_api.builds.export import TooFewExamples, export_build
from tuneflow_api.builds.prompts import (
    GeneratedExamples,
    more_like_prompt,
    system_prompt,
    valid_example,
)
from tuneflow_api.builds.quality import DuplicateIndex, check_example
from tuneflow_api.builds.schemas import (
    BuildOut,
    ExampleFilter,
    ExampleOut,
    ExamplePage,
    ExamplePatch,
    GenerateRequest,
    GenEstimate,
    MoreLikeThis,
)
from tuneflow_api.builds.views import build_out, example_out
from tuneflow_api.core import config
from tuneflow_api.estimator import count_tokens
from tuneflow_api.llm.factory import get_llm, llm_price
from tuneflow_api.llm.types import LlmClient, LlmError
from tuneflow_api.models import BuildChunk, BuildExample, BuildSource, DatasetBuild, User
from tuneflow_api.runs.budget import available_budget_usd, hold_for_build, record_llm_spend
from tuneflow_api.runs.schemas import DatasetOut

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/builds", tags=["builds"])

NOT_FOUND = "That set of examples could not be found."  # as in routers/builds.py
EXAMPLE_NOT_FOUND = "We couldn't find that example. It may have been deleted."
NO_TEXT = "Add some files with text first. Their text is still being read, or none could be found."
BUSY = "Examples are already being made, or were made, for this set. Start a new one to make more."
NOT_REVIEWING = "This works once the examples are made and ready to check."
BAD_TURNS = ("Each example needs a question from the person followed by an answer, taking turns, and no message "
             "may be empty.")
WORKER_DOWN = "The app's background worker isn't reachable right now. Wait a minute and try again."
MORE_OUT_TOKENS = 300  # per example, high side

StartGeneration = Callable[[str, dict], Awaitable[None]]


def get_llm_client(settings: Settings) -> LlmClient:
    """The connected AI (or the demo AI). Tests override this with FakeLlm."""
    try:
        return get_llm(settings)
    except LlmError:
        raise HTTPException(400, BUILD_ERRORS["llm_not_connected"]) from None


LlmDep = Annotated[LlmClient, Depends(get_llm_client)]


def inline_start(request: Request, background: BackgroundTasks, llm: LlmDep) -> StartGeneration:
    """Make the examples in this process, after the response is sent (demo mode, and tests)."""

    async def start(build_id: str, plan: dict) -> None:
        background.add_task(generate.run_build, request.app.state.session_factory, build_id, llm,
                            generate.GenPlan.from_dict(plan))

    return start


def get_start_generation(request: Request, background: BackgroundTasks, llm: LlmDep) -> StartGeneration:
    """Queue the worker job generate_build. In AI demo mode the API makes the examples itself, so a demo needs
    no worker. (`llm` is resolved first so that a missing provider is reported before anything changes.)"""
    if config.DEMO_LLM:
        return inline_start(request, background, llm)

    async def enqueue(build_id: str, plan: dict) -> None:
        pool = getattr(request.app.state, "arq_pool", None)
        if pool is None:
            from arq import create_pool
            from arq.connections import RedisSettings

            pool = await create_pool(RedisSettings.from_dsn(config.DEFAULT_REDIS_URL))
            request.app.state.arq_pool = pool
        await pool.enqueue_job("generate_build", build_id, plan)

    return enqueue


def visible_build(db, user: User, build_id: str) -> DatasetBuild:
    b = db.get(DatasetBuild, build_id)
    if b is None or (user.role != "admin" and b.user_id != user.id):
        raise HTTPException(404, NOT_FOUND)
    return b


def visible_example(db, b: DatasetBuild, example_id: int) -> BuildExample:
    e = db.get(BuildExample, example_id)
    if e is None or e.build_id != b.id or e.deleted:
        raise HTTPException(404, EXAMPLE_NOT_FOUND)
    return e


def _owner(db, b: DatasetBuild) -> User:
    return db.get(User, b.user_id)


def _known_price(settings) -> tuple[float, float]:
    """The AI model's price; with none known no spending cap can be kept, so nothing is made (the demo AI is
    free and always priced)."""
    price = llm_price(settings)
    if price is None:
        raise HTTPException(400, BUILD_ERRORS["price_unknown"])
    return price


def _has_text(db, b: DatasetBuild) -> bool:
    return bool(db.scalar(select(func.count()).select_from(BuildChunk).where(BuildChunk.build_id == b.id)))


@router.get("/{build_id}/estimate", response_model=GenEstimate)
def estimate(build_id: str, user: CurrentUser, db: DbSession, settings: Settings,
             target: Annotated[int | None, Query(ge=10, le=5000)] = None):
    b = visible_build(db, user, build_id)
    if not _has_text(db, b):
        raise HTTPException(400, NO_TEXT)
    est, _ = make_estimate(db, b, _owner(db, b), settings, target)
    return est


@router.post("/{build_id}/generate", response_model=BuildOut)
async def start_generating(build_id: str, body: GenerateRequest, user: CurrentUser, db: DbSession,
                           settings: Settings, start: Annotated[StartGeneration, Depends(get_start_generation)]):
    b = visible_build(db, user, build_id)
    if b.status not in ("ready", "failed"):
        raise HTTPException(409, BUSY)
    if not _has_text(db, b):
        raise HTTPException(400, NO_TEXT)
    _known_price(settings)
    # No await from the budget check to the commit: on the API's event loop, a second build started at the
    # same moment checks only after this one's hold is saved, so the two can't both spend the same money.
    est, plan = make_estimate(db, b, _owner(db, b), settings, body.target_examples)
    if not est.fits_monthly_budget:
        raise HTTPException(400, BUILD_ERRORS["over_monthly_budget"])
    # A retry after a failure starts again from nothing (what it already cost stays counted).
    db.query(BuildExample).filter(BuildExample.build_id == b.id).delete(synchronize_session=False)
    # Hold the most this try may spend (its cap); what earlier tries cost is already counted as spent.
    hold_for_build(db, b, plan.cap_usd)
    b.status, b.target_examples, b.progress = "generating", est.n_examples, 0.0
    b.error_code = b.error_detail = None
    db.commit()
    try:
        await start(b.id, plan.to_dict())
    except Exception:
        log.exception("could not queue generate_build for %s", b.id)
        b.status, b.progress = "ready", None
        db.commit()
        raise HTTPException(503, WORKER_DOWN) from None
    db.refresh(b)
    out = build_out(db, b, is_admin=user.role == "admin")
    out.status = "generating"  # what was started, even if a fast in-process run already finished
    return out


def _filtered(q, f: ExampleFilter):
    if f == "test":
        return q.where(BuildExample.is_test.is_(True))
    if f == "flagged":
        return q.where(BuildExample.issues_json != "[]")
    if f == "liked":
        return q.where(BuildExample.rating == 1)
    if f == "disliked":
        return q.where(BuildExample.rating == -1)
    return q


def _source_names(db, examples: list[BuildExample]) -> dict[int, str]:
    chunk_ids = {e.chunk_id for e in examples if e.chunk_id is not None}
    if not chunk_ids:
        return {}
    rows = db.execute(select(BuildChunk.id, BuildSource.name).join(BuildSource, BuildSource.id == BuildChunk.source_id)
                      .where(BuildChunk.id.in_(chunk_ids))).all()
    return dict(rows)


@router.get("/{build_id}/examples", response_model=ExamplePage)
def list_examples(build_id: str, user: CurrentUser, db: DbSession, filter: ExampleFilter = "all",
                  offset: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=200)] = 50):
    b = visible_build(db, user, build_id)
    base = _filtered(select(BuildExample).where(BuildExample.build_id == b.id, BuildExample.deleted.is_(False)),
                     filter)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    items = db.scalars(base.order_by(BuildExample.id).offset(offset).limit(limit)).all()
    names = _source_names(db, items)
    return ExamplePage(items=[example_out(e, names.get(e.chunk_id)) for e in items], total=total)


def _check_turns(messages: list[dict]) -> list[dict]:
    """A leading system message is allowed; the rest must be a proper conversation."""
    body = messages[1:] if messages and messages[0]["role"] == "system" else messages
    if not valid_example("any", body):
        raise HTTPException(400, BAD_TURNS)
    return messages


def _others_index(db, b: DatasetBuild, exclude: int | None = None) -> DuplicateIndex:
    seen = DuplicateIndex()
    for eid, msgs in db.execute(select(BuildExample.id, BuildExample.messages_json).where(
            BuildExample.build_id == b.id, BuildExample.deleted.is_(False))).all():
        if eid != exclude:
            seen.add(eid, json.loads(msgs))
    return seen


def _chunk(db, chunk_id: int | None) -> BuildChunk | None:
    return db.get(BuildChunk, chunk_id) if chunk_id is not None else None


@router.patch("/{build_id}/examples/{example_id}", response_model=ExampleOut)
def patch_example(build_id: str, example_id: int, body: ExamplePatch, user: CurrentUser, db: DbSession):
    b = visible_build(db, user, build_id)
    e = visible_example(db, b, example_id)
    if body.messages is not None:
        msgs = _check_turns([m.model_dump() for m in body.messages])
        chunk = _chunk(db, e.chunk_id)
        issues = check_example(msgs, chunk.text if chunk else None, b.goal, _others_index(db, b, exclude=e.id))
        e.messages_json, e.issues_json = json.dumps(msgs), json.dumps(issues)
        if e.origin == "generated":
            e.origin = "edited"
    if body.rating is not None:
        e.rating = body.rating
    if body.is_test is not None:
        e.is_test = body.is_test
    db.commit()
    return example_out(e, _source_names(db, [e]).get(e.chunk_id))


@router.delete("/{build_id}/examples/{example_id}", status_code=204)
def delete_example(build_id: str, example_id: int, user: CurrentUser, db: DbSession):
    b = visible_build(db, user, build_id)
    e = visible_example(db, b, example_id)
    e.deleted = True
    db.commit()
    return Response(status_code=204)


MORE_ERRORS = {
    "auth": (400, "llm_key_invalid"),
    "rate_limited": (503, "llm_rate_limited"),
    "unavailable": (503, "llm_unreachable"),
    "bad_request": (400, "llm_bad_model"),
    "refused": (400, "llm_refused"),
}


@router.post("/{build_id}/examples/more", response_model=list[ExampleOut])
async def more_like_this(build_id: str, body: MoreLikeThis, user: CurrentUser, db: DbSession, settings: Settings,
                         llm: LlmDep):
    b = visible_build(db, user, build_id)
    if b.status != "reviewing":
        raise HTTPException(409, NOT_REVIEWING)
    like = visible_example(db, b, body.example_id)
    chunk = _chunk(db, like.chunk_id)
    source = db.get(BuildSource, chunk.source_id) if chunk else None
    example = [m for m in json.loads(like.messages_json) if m["role"] != "system"]
    user_msg = more_like_prompt(b.goal, chunk.text if chunk else None, chunk.heading if chunk else None,
                                source.name if source else None, example, body.n)
    system = system_prompt(b.goal)
    max_tokens = min(16000, body.n * MORE_OUT_TOKENS * 3 + 4000)
    # Reserve the longest answer the call may return, so it can't cost more than was checked.
    high = call_usd(_known_price(settings), count_tokens(system + user_msg) * 1.5, max_tokens)
    if high > available_budget_usd(db, _owner(db, b)):
        raise HTTPException(400, BUILD_ERRORS["over_monthly_budget"])
    try:
        result = await llm.generate_json(system=system, user=user_msg, schema=GeneratedExamples,
                                         max_tokens=max_tokens)
    except LlmError as exc:
        lost = float(getattr(exc, "cost_usd", 0.0))
        b.gen_cost_usd = (b.gen_cost_usd or 0.0) + lost
        record_llm_spend(db, b.user_id, b.id, lost)
        db.commit()
        log.warning("more like this for %s failed: %s", b.id, exc)
        status, code = MORE_ERRORS.get(exc.code, (502, "unknown"))
        raise HTTPException(status, BUILD_ERRORS[code]) from None
    b.gen_cost_usd = (b.gen_cost_usd or 0.0) + result.cost_usd
    record_llm_spend(db, b.user_id, b.id, result.cost_usd)
    seen = _others_index(db, b)
    made: list[BuildExample] = []
    for ex in result.parsed.examples[: body.n]:
        msgs = [m.model_dump() for m in ex.messages]
        if not valid_example(b.goal, msgs):
            continue
        row = BuildExample(build_id=b.id, chunk_id=like.chunk_id, messages_json=json.dumps(msgs),
                           issues_json=json.dumps(check_example(msgs, chunk.text if chunk else None, b.goal, seen)))
        db.add(row)
        db.flush()
        seen.add(row.id, msgs)
        made.append(row)
    db.commit()
    name = source.name if source else None
    return [example_out(e, name) for e in made]


@router.post("/{build_id}/export", response_model=DatasetOut)
async def export(build_id: str, request: Request, user: CurrentUser, db: DbSession):
    b = visible_build(db, user, build_id)
    if b.status != "reviewing":
        raise HTTPException(409, NOT_REVIEWING)
    try:
        ds = await run_in_threadpool(export_build, db, b, Path(request.app.state.data_dir))
    except TooFewExamples as exc:
        raise HTTPException(400, exc.message()) from None
    return DatasetOut(id=ds.id, filename=ds.filename, format="chat", n_examples=ds.n_examples, n_tokens=ds.n_tokens)
