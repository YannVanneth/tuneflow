"""Browser chat playground routes under /api/runs/{run_id}/playground."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from tuneflow_api.auth import CurrentUser, DbSession, Settings
from tuneflow_api.core.instance_key import install_id as install_id_for
from tuneflow_api.playground.schemas import ChatRequest, PlaygroundStatus, StartPlaygroundRequest
from tuneflow_api.playground.service import (
    NO_ACTIVE_SESSION_MSG,
    PlaygroundError,
    _active_session_for_run,
    playground_status,
    proxy_chat_stream,
    start_cpu_session,
    start_gpu_session,
    stop_session,
)
from tuneflow_api.routers.estimates import Vast
from tuneflow_api.routers.runs import get_visible_run

router = APIRouter(prefix="/api/runs/{run_id}/playground", tags=["playground"])


@router.get("", response_model=PlaygroundStatus)
async def get_playground(run_id: str, user: CurrentUser, db: DbSession, vast: Vast) -> PlaygroundStatus:
    run = get_visible_run(db, user, run_id)
    return await playground_status(db, vast, run, user)


@router.post("/start", response_model=PlaygroundStatus)
async def start_playground(
    run_id: str,
    body: StartPlaygroundRequest,
    request: Request,
    user: CurrentUser,
    db: DbSession,
    settings: Settings,
    vast: Vast,
) -> PlaygroundStatus:
    run = get_visible_run(db, user, run_id)
    hf_token = settings.get("huggingface.fallback_token")
    try:
        if body.mode == "cpu":
            start_cpu_session(db, run, user, data_dir=request.app.state.data_dir, hf_token=hf_token)
        else:
            keys = request.app.state.keys
            await start_gpu_session(
                db,
                vast,
                run,
                user,
                install_id=install_id_for(keys.hmac_key),
                fernet=keys.fernet,
                image=settings.get("defaults.runner_image"),
                hf_token=hf_token,
            )
    except PlaygroundError as exc:
        raise HTTPException(exc.status, exc.message) from None
    return await playground_status(db, vast, run, user)


@router.post("/chat")
async def chat_playground(
    run_id: str,
    body: ChatRequest,
    request: Request,
    user: CurrentUser,
    db: DbSession,
):
    run = get_visible_run(db, user, run_id)
    pg = _active_session_for_run(db, run.id)
    if pg is None:
        raise HTTPException(409, NO_ACTIVE_SESSION_MSG)
    if pg.user_id != user.id:
        raise HTTPException(404, "Not found.")
    try:
        stream = await proxy_chat_stream(
            db, pg, body.messages, fernet=request.app.state.keys.fernet
        )
    except PlaygroundError as exc:
        raise HTTPException(exc.status, exc.message) from None
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/stop", response_model=PlaygroundStatus)
async def stop_playground(run_id: str, user: CurrentUser, db: DbSession, vast: Vast) -> PlaygroundStatus:
    run = get_visible_run(db, user, run_id)
    pg = _active_session_for_run(db, run.id)
    if pg is not None:
        if pg.user_id != user.id:
            raise HTTPException(404, "Not found.")
        await stop_session(db, vast, pg)
    return await playground_status(db, vast, run, user)
