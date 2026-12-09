"""The per-user monthly budget: the one place that counts what is spent and held back, for GPU runs and for
making training examples with an AI alike.

- spent: GPU spend of runs created this month + AI spend paid this month (UTC), from the llm_spend ledger,
  which keeps a deleted build's spend;
- held: what active runs may still spend (cap - spent) + what builds making examples may still spend
  (this try's hold - what it has spent so far); a hold is released when its build stops making examples;
- available = budget - spent - held. Every check (run estimate, starting a run, pricing and making examples)
  uses it, so two things started at once can never both spend the same money.
"""

from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from tuneflow_api.models import (
    BuildBudgetHold,
    DatasetBuild,
    LlmSpend,
    PlaygroundSession,
    Run,
    User,
)
from tuneflow_api.runs.schemas import ACTIVE_PHASES


def month_start(now: datetime | None = None) -> datetime:
    now = now or datetime.now(UTC)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def gpu_spent_this_month(db: Session, user_id: int, now: datetime | None = None) -> float:
    """GPU spend of this person's runs created since the 1st of this month (UTC)."""
    total = db.scalar(
        select(func.coalesce(func.sum(Run.spent_usd), 0.0)).where(
            Run.user_id == user_id, Run.created_at >= month_start(now)
        )
    )
    return float(total or 0.0)


def llm_spent_this_month(db: Session, user_id: int, now: datetime | None = None) -> float:
    """What making examples cost this person this month: AI spend paid since the 1st (UTC), deleted builds
    included."""
    total = db.scalar(
        select(func.coalesce(func.sum(LlmSpend.usd), 0.0)).where(
            LlmSpend.user_id == user_id, LlmSpend.created_at >= month_start(now)
        )
    )
    return float(total or 0.0)


def record_llm_spend(db: Session, user_id: int, build_id: str | None, usd: float) -> None:
    """Add AI spend to the ledger the monthly budget counts (llm_spend). The caller commits."""
    if usd > 0:
        db.add(LlmSpend(user_id=user_id, build_id=build_id, usd=usd))


def playground_spent_this_month(db: Session, user_id: int, now: datetime | None = None) -> float:
    """GPU playground spend of this person's sessions created since the 1st of this month (UTC)."""
    total = db.scalar(
        select(func.coalesce(func.sum(PlaygroundSession.spent_usd), 0.0)).where(
            PlaygroundSession.user_id == user_id,
            PlaygroundSession.mode == "gpu",
            PlaygroundSession.created_at >= month_start(now),
        )
    )
    return float(total or 0.0)


def spent_this_month(db: Session, user_id: int, now: datetime | None = None) -> float:
    """GPU runs, GPU playground and AI spend together."""
    return (
        gpu_spent_this_month(db, user_id, now)
        + llm_spent_this_month(db, user_id, now)
        + playground_spent_this_month(db, user_id, now)
    )


def remaining_budget_usd(db: Session, user: User, now: datetime | None = None) -> float:
    return max(0.0, round(user.monthly_budget_usd - spent_this_month(db, user.id, now), 2))


def reserved_usd(db: Session, user_id: int, *, exclude_run_id: str | None = None) -> float:
    """Money this person's other active runs (cap - spent so far) and builds still making examples (hold -
    spent so far) may still spend."""
    q = select(func.coalesce(func.sum(Run.cost_cap_usd - Run.spent_usd), 0.0)).where(
        Run.user_id == user_id, Run.status.in_(ACTIVE_PHASES)
    )
    if exclude_run_id:
        q = q.where(Run.id != exclude_run_id)
    runs = max(0.0, float(db.scalar(q) or 0.0))
    holds = db.execute(
        select(BuildBudgetHold.build_id, BuildBudgetHold.usd, BuildBudgetHold.created_at)
        .join(DatasetBuild, DatasetBuild.id == BuildBudgetHold.build_id)
        .where(BuildBudgetHold.user_id == user_id, DatasetBuild.status == "generating")
    ).all()
    held = 0.0
    for build_id, usd, since in holds:
        # Only what this try has spent since its hold began; earlier tries' spend is already counted as spent.
        held += max(0.0, usd - build_spent_since(db, build_id, since))
    pg_held = max(
        0.0,
        float(
            db.scalar(
                select(
                    func.coalesce(func.sum(PlaygroundSession.max_cost_usd - PlaygroundSession.spent_usd), 0.0)
                ).where(
                    PlaygroundSession.user_id == user_id,
                    PlaygroundSession.mode == "gpu",
                    PlaygroundSession.status.in_(("starting", "ready")),
                )
            )
            or 0.0
        ),
    )
    return runs + held + pg_held


def build_spent_since(db: Session, build_id: str, since: datetime) -> float:
    """AI spend on one build since `since` (from the ledger)."""
    return float(db.scalar(select(func.coalesce(func.sum(LlmSpend.usd), 0.0)).where(
        LlmSpend.build_id == build_id, LlmSpend.created_at >= since)) or 0.0)


def hold_for_build(db: Session, build: DatasetBuild, usd: float) -> None:
    """Hold `usd` of the owner's budget (this try's cap) while `build` makes examples, replacing any earlier
    hold. It counts only while the build is `generating`, minus what was spent since it began. The caller
    commits, in the same transaction that marks the build `generating`."""
    hold = db.get(BuildBudgetHold, build.id)
    if hold is None:
        db.add(BuildBudgetHold(build_id=build.id, user_id=build.user_id, usd=usd, created_at=datetime.now(UTC)))
    else:
        hold.usd, hold.user_id, hold.created_at = usd, build.user_id, datetime.now(UTC)


def release_hold(db: Session, build_id: str) -> None:
    """The build stopped making examples: give back what it held. The caller commits."""
    db.execute(delete(BuildBudgetHold).where(BuildBudgetHold.build_id == build_id))


def available_budget_usd(db: Session, user: User, *, exclude_run_id: str | None = None) -> float:
    """Monthly budget left once every other active run and example-making build is allowed to reach its cap.
    The one figure the run estimate, GET /api/runs/limits, starting a run, and pricing and making examples
    all use."""
    left = remaining_budget_usd(db, user) - reserved_usd(db, user.id, exclude_run_id=exclude_run_id)
    return max(0.0, round(left, 2))
