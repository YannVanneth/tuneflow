"""First-run setup wizard: create the admin, then mark setup as finished."""

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import func, select

from tuneflow_api.auth import AdminUser, DbSession, Settings, issue_session
from tuneflow_api.models import User
from tuneflow_api.schemas import UserCreate, UserOut
from tuneflow_api.users_common import create_user

router = APIRouter(prefix="/api/setup", tags=["setup"])


def _has_users(db) -> bool:
    return (db.scalar(select(func.count()).select_from(User)) or 0) > 0


@router.get("/status")
def setup_status(db: DbSession, settings: Settings):
    return {
        "needs_admin": not _has_users(db),
        "completed": settings.setup_completed,
        "status": settings.status(),
    }


@router.post("/admin", status_code=201, response_model=UserOut)
def create_first_admin(
    body: UserCreate, request: Request, response: Response, db: DbSession, settings: Settings
):
    if _has_users(db):
        raise HTTPException(409, "The admin account already exists. Please sign in instead.")
    user = create_user(db, settings, body, role="admin")
    issue_session(request, response, user)
    return user


@router.post("/complete")
def complete_setup(_: AdminUser, settings: Settings):
    settings.mark_setup_completed()
    return {"completed": True}
