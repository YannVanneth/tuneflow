from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy.orm import Session

from tuneflow_api.models import User
from tuneflow_api.settings_service import SettingsService

COOKIE_NAME = "tf_session"
SESSION_MAX_AGE = 60 * 60 * 24 * 30
_hasher = PasswordHasher()


def hash_password(pw: str) -> str:
    return _hasher.hash(pw)


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return _hasher.verify(hashed, pw)
    except VerifyMismatchError:
        return False


def _serializer(request: Request) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(request.app.state.keys.session_secret, salt="session")


def issue_session(request: Request, response, user: User) -> None:
    token = _serializer(request).dumps({"uid": user.id})
    response.set_cookie(COOKIE_NAME, token, max_age=SESSION_MAX_AGE, httponly=True, samesite="lax")


def get_db(request: Request):
    db = request.app.state.session_factory()
    try:
        yield db
    finally:
        db.close()


DbSession = Annotated[Session, Depends(get_db)]


def get_settings(request: Request, db: DbSession) -> SettingsService:
    return SettingsService(db, request.app.state.keys)


Settings = Annotated[SettingsService, Depends(get_settings)]


def current_user(request: Request, db: DbSession) -> User:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(401, "Please sign in")
    try:
        data = _serializer(request).loads(token, max_age=SESSION_MAX_AGE)
    except (BadSignature, SignatureExpired):
        raise HTTPException(401, "Please sign in") from None
    user = db.get(User, data["uid"])
    if user is None:
        raise HTTPException(401, "Please sign in")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require_admin(user: CurrentUser) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Only an admin can do this")
    return user


AdminUser = Annotated[User, Depends(require_admin)]
