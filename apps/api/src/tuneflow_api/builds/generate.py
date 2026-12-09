"""Make training examples from a build's pieces of text (a worker job, or in-process in demo mode and tests).

- Pieces are sent to the AI 4 at a time. After each one, its examples are saved (with their quality marks) and
  the build's spend and progress are updated, so nothing already paid for is lost.
- Before each call, the spend so far plus what the calls in flight may still cost plus this call's high
  estimate must stay within the plan's cap (the estimate's high figure +20%, or the budget left). Otherwise
  generation stops without making the call.
- A refused or malformed answer skips only its own piece. A rejected key, an unknown model, a rate limit that
  outlasted the SDK's retries or an unreachable provider stops everything still waiting.
- At the end: with at least 10 examples, some are held out as test questions and the build goes to
  `reviewing`; otherwise it goes to `failed` with a plain sentence. The spend is kept either way, and the
  build's hold on the monthly budget is released.
- A run is safe to repeat: pieces that already have examples are skipped, and what this try already spent
  (the llm_spend ledger since its budget hold began) counts toward the cap from the start.
- If the job is cancelled (arq's timeout, a worker shutdown) or stops making progress (the worker's
  end_stuck_builds cron), the build ends the same way, with `gen_interrupted` when too few were made.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from tuneflow_api.builds.estimate import CONCURRENCY, GenPlan
from tuneflow_api.builds.prompts import GeneratedExamples, system_prompt, user_prompt, valid_example
from tuneflow_api.builds.quality import DuplicateIndex, check_example
from tuneflow_api.llm.types import LlmClient, LlmError
from tuneflow_api.models import (
    BuildBudgetHold,
    BuildChunk,
    BuildExample,
    BuildSource,
    DatasetBuild,
)
from tuneflow_api.runs.budget import build_spent_since, record_llm_spend, release_hold

log = logging.getLogger(__name__)

MIN_EXAMPLES = 10
MAX_TEST = 20
TEST_SHARE = 0.05
STOP_ALL = frozenset({"auth", "bad_request", "rate_limited", "unavailable"})
ERROR_CODES = {"auth": "llm_key_invalid", "rate_limited": "llm_rate_limited", "refused": "llm_refused",
               "bad_request": "llm_bad_model", "unavailable": "llm_unreachable"}
MAX_DETAIL = 2000


def build_error_code(err: LlmError) -> str:
    return ERROR_CODES.get(err.code, "unknown")


def test_count(n_examples: int) -> int:
    """How many examples to hold out as test questions: 5%, at most 20."""
    return min(MAX_TEST, round(n_examples * TEST_SHARE))


test_count.__test__ = False  # not a pytest test


def _spread(ids: list[int], k: int) -> list[int]:
    return [ids[math.floor((i + 0.5) * len(ids) / k)] for i in range(k)] if k else []


def pick_test_examples(rows: list[tuple[int, str, bool]], n: int) -> list[int]:
    """Ids of n examples to hold out, from rows of (id, source id, flagged): shared out across sources in turn,
    spread through each source, and examples with no quality marks first."""
    by_source: OrderedDict[str, list[tuple[int, bool]]] = OrderedDict()
    for eid, source, flagged in rows:
        by_source.setdefault(source, []).append((eid, flagged))
    quota = dict.fromkeys(by_source, 0)
    left = min(n, len(rows))
    while left > 0:
        for source, items in by_source.items():
            if left and quota[source] < len(items):
                quota[source] += 1
                left -= 1
    picked: list[int] = []
    for source, items in by_source.items():
        clean = [eid for eid, flagged in items if not flagged]
        marked = [eid for eid, flagged in items if flagged]
        k = quota[source]
        picked += _spread(clean, k) if k <= len(clean) else clean + _spread(marked, k - len(clean))
    return picked


@dataclass
class _State:
    spent: float = 0.0
    reserved: float = 0.0
    done: int = 0
    made: int = 0
    stop: bool = False
    gone: bool = False  # the build was deleted while its examples were being made
    budget_stopped: bool = False
    problems: list[LlmError] = field(default_factory=list)


async def run_build(session_factory, build_id: str, llm: LlmClient, plan: GenPlan) -> None:
    db = session_factory()
    try:
        await _run(db, build_id, llm, plan)
    except asyncio.CancelledError:
        # arq cancels the job on its timeout or a shutdown: end the build (keeping what was made and paid
        # for) and free its hold, then let the cancellation carry on.
        log.warning("making examples for %s was cancelled", build_id)
        db.rollback()
        b = db.get(DatasetBuild, build_id)
        if b is None:
            _drop_orphans(db, build_id)
        else:
            end_interrupted(db, b, "the job was cancelled (it ran too long or the worker stopped)")
        raise
    except Exception as exc:
        log.exception("making examples for %s crashed", build_id)
        db.rollback()
        b = db.get(DatasetBuild, build_id)
        if b is None:
            _drop_orphans(db, build_id)
        elif b.status == "generating":
            b.status, b.error_code = "failed", "unknown"
            b.error_detail = f"generation crashed: {type(exc).__name__}: {exc}"[:MAX_DETAIL]
            release_hold(db, build_id)
            db.commit()
    finally:
        db.close()


def _exists(db: Session, build_id: str) -> bool:
    return db.scalar(select(DatasetBuild.id).where(DatasetBuild.id == build_id)) is not None


def _spent_this_try(db: Session, build_id: str) -> float:
    """What this try has already paid: the ledger since its budget hold began (0 with no hold)."""
    since = db.scalar(select(BuildBudgetHold.created_at).where(BuildBudgetHold.build_id == build_id))
    return 0.0 if since is None else build_spent_since(db, build_id, since)


def _still_generating(db: Session, build_id: str) -> bool:
    """False once the build is gone or was ended by someone else (the stuck-build cron)."""
    return db.scalar(select(DatasetBuild.status).where(DatasetBuild.id == build_id)) == "generating"


def end_interrupted(db: Session, b: DatasetBuild, detail: str) -> None:
    """End a build whose generation stopped before finishing: review what was made if there is enough,
    else fail with `gen_interrupted`. What was spent stays counted; the hold is released."""
    if b.status != "generating":
        return
    _settle(db, b, "gen_interrupted", f"stopped before finishing: {detail}")


def end_stuck_builds(db: Session, minutes: float, now: datetime | None = None) -> list[str]:
    """End every build still `generating` with no progress for `minutes` (its job is gone)."""
    cutoff = (now or datetime.now(UTC)) - timedelta(minutes=minutes)
    stuck = db.scalars(select(DatasetBuild).where(DatasetBuild.status == "generating",
                                                  DatasetBuild.updated_at < cutoff)).all()
    for b in stuck:
        log.warning("making examples for %s made no progress for %s minutes; ending it", b.id, minutes)
        end_interrupted(db, b, f"no progress for {minutes:g} minutes")
    return [b.id for b in stuck]


def _spent_on_gone(db: Session, user_id: int, build_id: str, cost: float) -> None:
    """A call finished after its build was deleted: what it cost still counts against the budget."""
    if cost > 0:
        db.rollback()
        record_llm_spend(db, user_id, build_id, cost)
        db.commit()


def _drop_orphans(db: Session, build_id: str) -> None:
    """The build was deleted mid-run: remove any example saved for it after its own clean-up ran."""
    db.rollback()
    db.query(BuildExample).filter(BuildExample.build_id == build_id).delete(synchronize_session=False)
    db.commit()
    log.info("build %s was deleted while making examples; stopped", build_id)


async def _run(db: Session, build_id: str, llm: LlmClient, plan: GenPlan) -> None:
    b = db.get(DatasetBuild, build_id)
    if b is None or b.status != "generating":
        return
    chunks = {c.id: c for c in db.scalars(select(BuildChunk).where(BuildChunk.build_id == build_id,
                                                                    BuildChunk.id.in_(plan.chunk_ids)))}
    names = dict(db.execute(select(BuildSource.id, BuildSource.name).where(BuildSource.build_id == build_id)).all())
    planned = [cid for cid in plan.chunk_ids if cid in chunks]
    made_from = set(db.scalars(select(BuildExample.chunk_id).where(BuildExample.build_id == build_id,
                                                                   BuildExample.chunk_id.in_(planned))))
    order = [cid for cid in planned if cid not in made_from]  # a re-run never pays for a piece twice
    seen = DuplicateIndex()
    for e in db.scalars(select(BuildExample).where(BuildExample.build_id == build_id,
                                                   BuildExample.deleted.is_(False))):
        seen.add(e.id, json.loads(e.messages_json))
    system = system_prompt(b.goal)
    st = _State(spent=_spent_this_try(db, build_id), done=len(planned) - len(order))
    sem = asyncio.Semaphore(CONCURRENCY)
    b.progress = round(st.done / max(1, len(planned)), 4)
    b.updated_at = datetime.now(UTC)  # the stuck-build clock starts now, not when the job was queued
    db.commit()

    user_id = b.user_id

    def save(cost: float) -> None:
        st.done += 1
        b.gen_cost_usd = (b.gen_cost_usd or 0.0) + cost
        record_llm_spend(db, user_id, build_id, cost)
        b.progress = round(st.done / max(1, len(planned)), 4)
        db.commit()

    async def one(cid: int) -> None:
        async with sem:
            if st.stop:
                return
            if not _still_generating(db, build_id):
                st.stop = True
                st.gone = st.gone or not _exists(db, build_id)
                return
            high = plan.call_high_usd.get(cid, 0.0)
            if st.spent + st.reserved + high > plan.cap_usd + 1e-12:
                st.stop = st.budget_stopped = True
                return
            chunk = chunks[cid]
            st.reserved += high
            try:
                result = await llm.generate_json(
                    system=system, user=user_prompt(b.goal, chunk.text, chunk.heading, names.get(chunk.source_id),
                                                    plan.per_chunk),
                    schema=GeneratedExamples, max_tokens=plan.max_tokens)
            except LlmError as exc:
                cost = float(getattr(exc, "cost_usd", 0.0))
                st.problems.append(exc)
                st.stop = st.stop or exc.code in STOP_ALL
            except Exception as exc:  # noqa: BLE001 - one bad answer must not lose the others
                log.warning("making examples for %s: piece %s failed: %r", build_id, cid, exc)
                cost = 0.0
                st.problems.append(LlmError("unknown", f"{type(exc).__name__}: {exc}"))
            else:
                cost = result.cost_usd
                if not _exists(db, build_id):
                    st.stop = st.gone = True
                    _spent_on_gone(db, user_id, build_id, cost)
                    return
                for ex in result.parsed.examples:
                    msgs = [m.model_dump() for m in ex.messages]
                    if not valid_example(b.goal, msgs):
                        continue
                    row = BuildExample(build_id=build_id, chunk_id=cid, messages_json=json.dumps(msgs),
                                       issues_json=json.dumps(check_example(msgs, chunk.text, b.goal, seen)))
                    db.add(row)
                    db.flush()
                    seen.add(row.id, msgs)
                    st.made += 1
            finally:
                st.reserved -= high
            if st.gone or not _exists(db, build_id):
                st.stop = st.gone = True
                db.rollback()
                _spent_on_gone(db, user_id, build_id, cost)
                return
            st.spent += cost
            save(cost)

    await asyncio.gather(*(one(cid) for cid in order))
    if st.gone or not _exists(db, build_id):
        _drop_orphans(db, build_id)
        return
    if not _still_generating(db, build_id):  # already ended by the stuck-build cron
        return
    _finish(db, b, st, plan)


def _finish(db: Session, b: DatasetBuild, st: _State, plan: GenPlan) -> None:
    details = "; ".join(str(p) for p in st.problems)
    if st.budget_stopped:
        details = ("stopped at the spending cap; " + details).rstrip("; ")
    stopping = next((p for p in st.problems if p.code in STOP_ALL), None)
    if stopping is not None:
        code = build_error_code(stopping)
    elif st.budget_stopped:  # the monthly budget left, or (usually) the price shown before starting
        code = "over_monthly_budget" if plan.cap_is_budget else "price_cap_reached"
    elif st.problems:
        code = build_error_code(st.problems[0])
    else:
        code = "no_examples"
    n = _settle(db, b, code, details)
    log.info("made %s examples for %s (%s), spent $%.4f", n, b.id, b.status, st.spent)


def _settle(db: Session, b: DatasetBuild, fail_code: str, details: str) -> int:
    """With at least 10 examples, hold some out as test questions and go to `reviewing`; otherwise fail with
    `fail_code`. Either way the build's hold on the budget is released. Returns the number of examples."""
    rows = db.execute(
        select(BuildExample.id, BuildChunk.source_id, BuildExample.issues_json)
        .join(BuildChunk, BuildChunk.id == BuildExample.chunk_id, isouter=True)
        .where(BuildExample.build_id == b.id, BuildExample.deleted.is_(False)).order_by(BuildExample.id)
    ).all()
    b.error_detail = details[:MAX_DETAIL] or None
    if len(rows) >= MIN_EXAMPLES:
        test_ids = set(pick_test_examples([(eid, src or "", issues != "[]") for eid, src, issues in rows],
                                          test_count(len(rows))))
        for e in db.scalars(select(BuildExample).where(BuildExample.id.in_(test_ids))):
            e.is_test = True
        b.status, b.error_code, b.progress = "reviewing", None, 1.0
    else:
        b.status, b.error_code = "failed", fail_code
    release_hold(db, b.id)
    db.commit()
    return len(rows)
