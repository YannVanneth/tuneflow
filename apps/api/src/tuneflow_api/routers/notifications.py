"""Per-user notification preferences ("Tell me when done") and test button."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from tuneflow_api.auth import CurrentUser, DbSession, Settings
from tuneflow_api.notify.channels import NotifyError
from tuneflow_api.notify.service import Channel, get_prefs_view, save_prefs, send_test_notification
from tuneflow_api.schemas import TestResult

router = APIRouter(prefix="/api/me/notifications", tags=["notifications"])


class SecretState(BaseModel):
    is_set: bool


class NotifyPrefsOut(BaseModel):
    channel: Channel
    target: SecretState
    on_done: bool
    on_failed: bool
    telegram_configured: bool


class NotifyPrefsIn(BaseModel):
    channel: Channel
    target: str | None = None
    on_done: bool = True
    on_failed: bool = True


class NotifyTestIn(BaseModel):
    channel: Channel | None = None
    target: str | None = None


@router.get("", response_model=NotifyPrefsOut)
def get_notifications(user: CurrentUser, db: DbSession, settings: Settings, request: Request):
    return get_prefs_view(db, settings, request.app.state.keys, user.id)


@router.put("", response_model=NotifyPrefsOut)
def update_notifications(
    body: NotifyPrefsIn, user: CurrentUser, db: DbSession, settings: Settings, request: Request
):
    try:
        save_prefs(
            db,
            request.app.state.keys,
            user.id,
            channel=body.channel,
            target=body.target,
            on_done=body.on_done,
            on_failed=body.on_failed,
        )
    except NotifyError as exc:
        raise HTTPException(400, exc.message) from None
    return get_prefs_view(db, settings, request.app.state.keys, user.id)


@router.post("/test", response_model=TestResult)
async def test_notifications(
    user: CurrentUser,
    db: DbSession,
    settings: Settings,
    request: Request,
    body: NotifyTestIn | None = None,
):
    return await send_test_notification(
        db,
        settings,
        request.app.state.keys,
        user.id,
        channel=body.channel if body is not None else None,
        target=body.target if body is not None else None,
    )
