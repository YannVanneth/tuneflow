"""Shared helpers for creating and validating user accounts."""

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from tuneflow_api.auth import hash_password
from tuneflow_api.models import User
from tuneflow_api.schemas import UserCreate
from tuneflow_api.settings_service import SettingsService

ROLES = ("admin", "member")
LANGUAGES = ("en", "km")


def normalize_email(email: str) -> str:
    return email.strip().lower()


def check_role(role: str) -> str:
    if role not in ROLES:
        raise HTTPException(400, "Role must be either admin or member.")
    return role


def check_budget(amount: float) -> float:
    if amount < 0:
        raise HTTPException(400, "The monthly budget can't be negative.")
    return amount


def find_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == normalize_email(email)))


def create_user(db: Session, settings: SettingsService, body: UserCreate, role: str) -> User:
    email = normalize_email(body.email)
    if "@" not in email:
        raise HTTPException(400, "Enter a valid email address, for example name@example.com.")
    if find_by_email(db, email) is not None:
        raise HTTPException(409, "Someone on the team already uses this email address.")
    budget = body.monthly_budget_usd
    if budget is None:
        budget = float(settings.get("defaults.user_monthly_budget_usd"))
    user = User(
        email=email,
        name=body.name.strip(),
        password_hash=hash_password(body.password),
        role=check_role(role),
        monthly_budget_usd=check_budget(budget),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
