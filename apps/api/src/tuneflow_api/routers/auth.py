"""Sign in, sign out and "who am I"."""

from fastapi import APIRouter, HTTPException, Request, Response

from tuneflow_api.auth import COOKIE_NAME, CurrentUser, DbSession, issue_session, verify_password
from tuneflow_api.schemas import LoginIn, UserOut
from tuneflow_api.users_common import find_by_email

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, request: Request, response: Response, db: DbSession):
    user = find_by_email(db, body.email)
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "That email and password don't match. Please try again.")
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
