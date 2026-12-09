"""Sign in, sign out and "who am I"."""

from fastapi import APIRouter, HTTPException, Request, Response

from tuneflow_api.auth import (
    COOKIE_NAME,
    CurrentUser,
    DbSession,
    hash_password,
    issue_session,
    verify_password,
)
from tuneflow_api.login_limiter import LOCKED_MESSAGE
from tuneflow_api.schemas import LoginIn, UserOut
from tuneflow_api.users_common import find_by_email, normalize_email

# Checked when the email is unknown, so a wrong email takes as long as a wrong password and
# response times don't reveal which emails have accounts.
_DUMMY_HASH = hash_password("not-a-real-password-just-for-equal-timing")

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, request: Request, response: Response, db: DbSession):
    limiter = request.app.state.login_limiter
    key = normalize_email(body.email)
    if limiter.is_locked(key):
        raise HTTPException(429, LOCKED_MESSAGE)
    user = find_by_email(db, body.email)
    ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not ok:
        limiter.record_failure(key)
        raise HTTPException(401, "That email and password don't match. Please try again.")
    limiter.reset(key)
    issue_session(request, response, user)
    return user


@router.post("/logout", status_code=204)
def logout():
    response = Response(status_code=204)
    response.delete_cookie(COOKIE_NAME, httponly=True, samesite="lax")
    return response


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return user
