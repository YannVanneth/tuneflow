"""Money already spent, for the per-user monthly budget."""

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from tuneflow_api.models import Run, User
from tuneflow_api.runs.schemas import ACTIVE_PHASES


def month_start(now: datetime | None = None) -> datetime:
    now = now or datetime.now(UTC)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def spent_this_month(db: Session, user_id: int, now: datetime | None = None) -> float:
    """GPU spend of this person's runs created since the 1st of this month (UTC)."""
    total = db.scalar(
        select(func.coalesce(func.sum(Run.spent_usd), 0.0)).where(
            Run.user_id == user_id, Run.created_at >= month_start(now)
        )
    )
    return float(total or 0.0)


def remaining_budget_usd(db: Session, user: User, now: datetime | None = None) -> float:
    return max(0.0, round(user.monthly_budget_usd - spent_this_month(db, user.id, now), 2))


def reserved_usd(db: Session, user_id: int, *, exclude_run_id: str | None = None) -> float:
    """Money this person's other active runs may still spend (cap - spent so far)."""
    q = select(func.coalesce(func.sum(Run.cost_cap_usd - Run.spent_usd), 0.0)).where(
        Run.user_id == user_id, Run.status.in_(ACTIVE_PHASES)
    )
    if exclude_run_id:
        q = q.where(Run.id != exclude_run_id)
    return max(0.0, float(db.scalar(q) or 0.0))


def available_budget_usd(db: Session, user: User, *, exclude_run_id: str | None = None) -> float:
    """Monthly budget left once every other active run is allowed to reach its cap. The one figure the
    estimate, GET /api/runs/limits and starting a run all use."""
    left = remaining_budget_usd(db, user) - reserved_usd(db, user.id, exclude_run_id=exclude_run_id)
    return max(0.0, round(left, 2))
