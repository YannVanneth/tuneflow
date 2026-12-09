"""Money already spent, for the per-user monthly budget."""

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from tuneflow_api.models import Run, User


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
