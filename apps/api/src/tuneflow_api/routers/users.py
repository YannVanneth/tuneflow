"""Team members and their monthly budgets (admin only)."""

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import select

from tuneflow_api.auth import AdminUser, DbSession, Settings, hash_password
from tuneflow_api.models import User
from tuneflow_api.schemas import UserCreate, UserOut, UserUpdate
from tuneflow_api.users_common import LANGUAGES, check_budget, check_role, create_user

router = APIRouter(prefix="/api/users", tags=["users"])


def _get(db, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "This team member no longer exists.")
    return user


@router.get("", response_model=list[UserOut])
def list_users(_: AdminUser, db: DbSession):
    return db.scalars(select(User).order_by(User.id)).all()


@router.post("", status_code=201, response_model=UserOut)
def add_user(body: UserCreate, _: AdminUser, db: DbSession, settings: Settings):
    return create_user(db, settings, body, role=body.role)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, admin: AdminUser, db: DbSession):
    user = _get(db, user_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("name") is not None:
        user.name = changes["name"].strip()
    if changes.get("role") is not None:
        role = check_role(changes["role"])
        if user.id == admin.id and role != "admin":
            raise HTTPException(400, "You can't remove your own admin role.")
        user.role = role
    if changes.get("monthly_budget_usd") is not None:
        user.monthly_budget_usd = check_budget(changes["monthly_budget_usd"])
    if changes.get("language") is not None:
        if changes["language"] not in LANGUAGES:
            raise HTTPException(400, "Language must be English (en) or Khmer (km).")
        user.language = changes["language"]
    if changes.get("password") is not None:
        user.password_hash = hash_password(changes["password"])
    db.commit()
    db.refresh(user)
    return user


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, admin: AdminUser, db: DbSession):
    if user_id == admin.id:
        raise HTTPException(400, "You can't remove your own account.")
    db.delete(_get(db, user_id))
    db.commit()
    return Response(status_code=204)
