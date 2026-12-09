"""Core logic for CPU and GPU playground sessions, pricing, budget safety, watchdog, and streaming proxy."""

from __future__ import annotations

import json
import logging
import secrets
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

import httpx
from cryptography.fernet import Fernet
from sqlalchemy import select
from sqlalchemy.orm import Session

from tuneflow_api.core import config
from tuneflow_api.estimator.catalog import get_model
from tuneflow_api.models import Artifact, PlaygroundSession, Run, User
from tuneflow_api.playground.cache import UnsafeModelUrlError, ensure_cached_gguf, find_gguf_url
from tuneflow_api.playground.schemas import (
    CPU_IDLE_TIMEOUT,
    CPU_MAX_MODEL_SIZE_B,
    GPU_BOOT_TIMEOUT,
    GPU_IDLE_TIMEOUT,
    GPU_MAX_DURATION,
    ChatMessage,
    CpuOption,
    GpuOption,
    PlaygroundSessionOut,
    PlaygroundStatus,
)
from tuneflow_api.providers.vast.types import Offer, OfferQuery, VastClient, VastError
from tuneflow_api.runs import budget
from tuneflow_api.runs.lifecycle import LABEL_PREFIX, aware

log = logging.getLogger(__name__)

ACTIVE_SESSION_STATES = ("starting", "ready")
MAX_PLAYGROUND_DPH_USD = 2.00
VLLM_PORT = 8000

CPU_BUSY_MSG = "Someone else is chatting, wait a moment."
CPU_TOO_LARGE_MSG = "This AI is too large for free CPU chat. Use Fast chat (GPU) instead."
CPU_NO_GGUF_MSG = "This training did not save a file for free CPU chat. Use Fast chat (GPU) instead."
RUN_NOT_READY_MSG = "You can chat with this AI once training is finished."
GPU_OWNER_ONLY_MSG = "Only the person who ran this training can start a paid GPU chat."
GPU_NO_WEIGHTS_MSG = "This training did not save a model that can be loaded on a GPU."
GPU_NO_VAST_MSG = "Connect Vast.ai in Settings to use Fast chat (GPU)."
GPU_NO_OFFER_MSG = "No suitable GPU is available right now. Please try again in a moment."
GPU_OVER_BUDGET_MSG = "Starting fast chat would go over your monthly budget."
NO_ACTIVE_SESSION_MSG = "Start a chat session first."
SESSION_NOT_READY_MSG = "Your AI is still getting ready. Wait a moment and try again."


class PlaygroundError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def _now() -> datetime:
    return datetime.now(UTC)


def _model_info(model_id: str) -> tuple[str, float, float]:
    """Return (friendly_label, size_b, min_vram_gb) for a run's model_id."""
    card = get_model(model_id)
    if card is not None:
        return card.label, card.size_b, float(card.min_vram_gb)
    # Unknown/custom model: assume too large for CPU and 16 GB VRAM for safety.
    return model_id, CPU_MAX_MODEL_SIZE_B + 1.0, 16.0


def _gpu_price_for_offer(offer: Offer) -> float:
    hours = GPU_MAX_DURATION.total_seconds() / 3600.0
    raw = offer.dph_usd * hours
    return max(0.01, round(raw, 2)) if offer.dph_usd > 0 else 0.0


def _gpu_spent_at(pg: PlaygroundSession, now: datetime) -> float:
    if pg.mode != "gpu" or pg.dph_usd <= 0:
        return pg.spent_usd or 0.0
    started = aware(pg.started_at) or aware(pg.created_at)
    if started is None:
        return pg.spent_usd or 0.0
    hours = max(0.0, (now - started).total_seconds() / 3600.0)
    spent = round(pg.dph_usd * hours, 6)
    if pg.max_cost_usd > 0:
        spent = min(spent, round(pg.max_cost_usd + pg.dph_usd / 60.0, 6))
    return max(pg.spent_usd or 0.0, spent)


def _session_out(pg: PlaygroundSession | None, now: datetime) -> PlaygroundSessionOut | None:
    if pg is None or pg.status not in ACTIVE_SESSION_STATES:
        return None
    seconds_left: int | None = None
    if pg.mode == "gpu" and pg.expires_at is not None:
        exp = aware(pg.expires_at)
        seconds_left = max(0, int((exp - now).total_seconds())) if exp else 0
    return PlaygroundSessionOut(
        id=pg.id,
        run_id=pg.run_id,
        mode=pg.mode,  # type: ignore[arg-type]
        status=pg.status,  # type: ignore[arg-type]
        gpu_name=pg.gpu_name,
        dph_usd=round(pg.dph_usd or 0.0, 4),
        max_cost_usd=round(pg.max_cost_usd or 0.0, 2),
        spent_usd=round(_gpu_spent_at(pg, now) if pg.mode == "gpu" else 0.0, 4),
        seconds_left=seconds_left,
        error=pg.error,
    )


def _active_session_for_run(db: Session, run_id: str) -> PlaygroundSession | None:
    return db.scalars(
        select(PlaygroundSession)
        .where(
            PlaygroundSession.run_id == run_id,
            PlaygroundSession.status.in_(ACTIVE_SESSION_STATES),
        )
        .order_by(PlaygroundSession.created_at.desc())
    ).first()


def _active_cpu_session(db: Session) -> PlaygroundSession | None:
    return db.scalars(
        select(PlaygroundSession)
        .where(
            PlaygroundSession.mode == "cpu",
            PlaygroundSession.status.in_(ACTIVE_SESSION_STATES),
        )
        .order_by(PlaygroundSession.created_at.desc())
    ).first()


def _expire_idle_cpu(db: Session, now: datetime) -> None:
    """Stop any CPU session that has been idle longer than CPU_IDLE_TIMEOUT."""
    for pg in db.scalars(
        select(PlaygroundSession).where(
            PlaygroundSession.mode == "cpu",
            PlaygroundSession.status.in_(ACTIVE_SESSION_STATES),
        )
    ).all():
        last = aware(pg.last_activity_at) or aware(pg.started_at) or aware(pg.created_at)
        if last is not None and now - last > CPU_IDLE_TIMEOUT:
            pg.status = "stopped"
            pg.stopped_at = now
    db.commit()


async def _pick_gpu_offer(vast: VastClient, min_vram_gb: float) -> Offer | None:
    query = OfferQuery(
        min_gpu_ram_gb=min_vram_gb,
        max_dph_usd=MAX_PLAYGROUND_DPH_USD,
        min_disk_gb=40,
    )
    offers = await vast.search_offers(query)
    if not offers:
        return None
    return min(offers, key=lambda o: o.dph_usd)


def _gpu_model_ref(run: Run) -> str | None:
    """Hugging Face repo or model reference for vLLM on a GPU playground instance."""
    if run.hf_repo and run.hf_repo.strip():
        return run.hf_repo.strip()
    return None


async def stop_session(
    db: Session,
    vast: VastClient | None,
    pg: PlaygroundSession,
    *,
    now: datetime | None = None,
    error: str | None = None,
) -> PlaygroundSession:
    """Stop a CPU or GPU session. For GPU sessions, always attempts to destroy the Vast instance."""
    now = now or _now()
    if pg.mode == "gpu":
        pg.spent_usd = _gpu_spent_at(pg, now)
        if pg.vast_instance_id is not None:
            if vast is None:
                pg.status = "destroy_failed"
                pg.error = error or pg.error
                db.commit()
                return pg
            try:
                await vast.destroy_instance(pg.vast_instance_id)
            except Exception as exc:  # noqa: BLE001
                log.warning("could not destroy playground instance %s: %s", pg.vast_instance_id, exc)
                pg.status = "destroy_failed"
                pg.error = error or pg.error
                db.commit()
                return pg
    pg.status = "failed" if error else "stopped"
    pg.error = error
    pg.stopped_at = now
    db.commit()
    return pg


async def _refresh_gpu_session(
    db: Session, vast: VastClient | None, pg: PlaygroundSession, now: datetime
) -> PlaygroundSession:
    """Refresh live cost, check expiry/idle, and promote starting -> ready when Vast exposes the endpoint."""
    if pg.mode != "gpu" or pg.status not in ACTIVE_SESSION_STATES:
        return pg

    pg.spent_usd = _gpu_spent_at(pg, now)
    exp = aware(pg.expires_at)
    if exp is not None and now >= exp:
        return await stop_session(db, vast, pg, now=now)

    last = aware(pg.last_activity_at) or aware(pg.started_at) or aware(pg.created_at)
    if pg.status == "ready" and last is not None and now - last > GPU_IDLE_TIMEOUT:
        return await stop_session(db, vast, pg, now=now)

    started = aware(pg.started_at) or aware(pg.created_at)
    if pg.status == "starting" and started is not None and now - started > GPU_BOOT_TIMEOUT:
        return await stop_session(
            db, vast, pg, now=now, error="The GPU took too long to start. Nothing more will be charged."
        )

    if vast is not None and pg.vast_instance_id is not None:
        try:
            info = await vast.show_instance(pg.vast_instance_id)
        except VastError:
            info = None
        else:
            if info is None or info.state == "exited":
                return await stop_session(
                    db, vast, pg, now=now, error="The rented GPU stopped unexpectedly."
                )
            if pg.status == "starting" and info.state == "running" and info.public_ip:
                port = (info.ports or {}).get(f"{VLLM_PORT}/tcp")
                if port is None and info.ports:
                    port = next(iter(info.ports.values()))
                if port is not None:
                    pg.backend_url = f"http://{info.public_ip}:{port}"
                    pg.status = "ready"
    db.commit()
    return pg


async def playground_status(
    db: Session,
    vast: VastClient | None,
    run: Run,
    user: User,
) -> PlaygroundStatus:
    now = _now()
    _expire_idle_cpu(db, now)

    active = _active_session_for_run(db, run.id)
    if active is not None and active.mode == "gpu":
        active = await _refresh_gpu_session(db, vast, active, now)

    model_label, size_b, min_vram_gb = _model_info(run.model_id)
    artifacts = list(db.scalars(select(Artifact).where(Artifact.run_id == run.id)).all())
    gguf_url = find_gguf_url(run, artifacts)
    run_ready = run.status == "ready"

    # CPU option
    cpu_busy_session = _active_cpu_session(db)
    cpu_busy = cpu_busy_session is not None and (
        cpu_busy_session.run_id != run.id or cpu_busy_session.user_id != user.id
    )
    if not run_ready:
        cpu_opt = CpuOption(available=False, busy=cpu_busy, reason=RUN_NOT_READY_MSG)
    elif size_b > CPU_MAX_MODEL_SIZE_B:
        cpu_opt = CpuOption(available=False, busy=cpu_busy, reason=CPU_TOO_LARGE_MSG)
    elif gguf_url is None:
        cpu_opt = CpuOption(available=False, busy=cpu_busy, reason=CPU_NO_GGUF_MSG)
    else:
        cpu_opt = CpuOption(available=True, busy=cpu_busy, reason=None)

    # GPU option
    can_start_gpu = user.id == run.user_id
    avail_budget = budget.available_budget_usd(db, user)
    model_ref = _gpu_model_ref(run)
    if not run_ready:
        gpu_opt = GpuOption(
            available=False,
            can_start=can_start_gpu,
            reason=RUN_NOT_READY_MSG,
            available_budget_usd=avail_budget,
        )
    elif model_ref is None:
        gpu_opt = GpuOption(
            available=False,
            can_start=can_start_gpu,
            reason=GPU_NO_WEIGHTS_MSG,
            available_budget_usd=avail_budget,
        )
    elif vast is None:
        gpu_opt = GpuOption(
            available=False,
            can_start=can_start_gpu,
            reason=GPU_NO_VAST_MSG,
            available_budget_usd=avail_budget,
        )
    else:
        offer: Offer | None = None
        try:
            offer = await _pick_gpu_offer(vast, min_vram_gb)
        except VastError as exc:
            log.warning("playground offer lookup failed: %s", exc)
        if offer is None:
            gpu_opt = GpuOption(
                available=False,
                can_start=can_start_gpu,
                reason=GPU_NO_OFFER_MSG,
                available_budget_usd=avail_budget,
            )
        else:
            price = _gpu_price_for_offer(offer)
            over = price > avail_budget + 1e-9
            gpu_opt = GpuOption(
                available=True,
                can_start=can_start_gpu,
                reason=GPU_OVER_BUDGET_MSG if over else None,
                price_usd=price,
                dph_usd=round(offer.dph_usd, 4),
                gpu_name=offer.gpu_name,
                available_budget_usd=avail_budget,
                over_budget=over,
            )

    return PlaygroundStatus(
        run_id=run.id,
        run_name=run.name,
        model_id=run.model_id,
        model_label=model_label,
        run_ready=run_ready,
        cpu=cpu_opt,
        gpu=gpu_opt,
        session=_session_out(active, now),
    )


def start_cpu_session(
    db: Session,
    run: Run,
    user: User,
    *,
    data_dir: Path,
    hf_token: str | None,
) -> PlaygroundSession:
    now = _now()
    _expire_idle_cpu(db, now)

    if run.status != "ready":
        raise PlaygroundError(400, RUN_NOT_READY_MSG)

    _, size_b, _ = _model_info(run.model_id)
    if size_b > CPU_MAX_MODEL_SIZE_B:
        raise PlaygroundError(400, CPU_TOO_LARGE_MSG)

    artifacts = list(db.scalars(select(Artifact).where(Artifact.run_id == run.id)).all())
    gguf_url = find_gguf_url(run, artifacts)
    if gguf_url is None:
        raise PlaygroundError(400, CPU_NO_GGUF_MSG)

    existing_cpu = _active_cpu_session(db)
    if existing_cpu is not None:
        if existing_cpu.run_id == run.id and existing_cpu.user_id == user.id:
            existing_cpu.last_activity_at = now
            db.commit()
            return existing_cpu
        raise PlaygroundError(409, CPU_BUSY_MSG)

    try:
        cached_path = ensure_cached_gguf(data_dir / "playground", run.id, gguf_url, hf_token=hf_token)
    except UnsafeModelUrlError as exc:
        raise PlaygroundError(400, str(exc)) from None
    except Exception as exc:  # noqa: BLE001
        log.warning("failed to download GGUF for %s: %s", run.id, exc)
        raise PlaygroundError(
            502, "We couldn't download your AI's file right now. Please try again in a moment."
        ) from None

    pg = PlaygroundSession(
        id=f"pg_{secrets.token_hex(8)}",
        run_id=run.id,
        user_id=user.id,
        mode="cpu",
        status="ready",
        model_name=cached_path.name,
        backend_url=config.PLAYGROUND_LLAMA_URL.rstrip("/"),
        started_at=now,
        last_activity_at=now,
    )
    db.add(pg)
    db.commit()
    return pg


async def start_gpu_session(
    db: Session,
    vast: VastClient | None,
    run: Run,
    user: User,
    *,
    install_id: str,
    fernet: Fernet,
    image: str,
    hf_token: str | None,
) -> PlaygroundSession:
    if user.id != run.user_id:
        raise PlaygroundError(403, GPU_OWNER_ONLY_MSG)
    if run.status != "ready":
        raise PlaygroundError(400, RUN_NOT_READY_MSG)

    existing = _active_session_for_run(db, run.id)
    if existing is not None and existing.mode == "gpu":
        return existing

    model_ref = _gpu_model_ref(run)
    if model_ref is None:
        raise PlaygroundError(400, GPU_NO_WEIGHTS_MSG)
    if vast is None:
        raise PlaygroundError(400, GPU_NO_VAST_MSG)

    _, _, min_vram_gb = _model_info(run.model_id)
    try:
        offer = await _pick_gpu_offer(vast, min_vram_gb)
    except VastError:
        raise PlaygroundError(502, GPU_NO_OFFER_MSG) from None
    if offer is None:
        raise PlaygroundError(400, GPU_NO_OFFER_MSG)

    max_cost = _gpu_price_for_offer(offer)
    avail = budget.available_budget_usd(db, user)
    if max_cost > avail + 1e-9:
        raise PlaygroundError(400, GPU_OVER_BUDGET_MSG)

    session_id = f"pg_{secrets.token_hex(8)}"
    label = f"{LABEL_PREFIX}{install_id}-{session_id}"
    bearer = secrets.token_urlsafe(32)
    env = {
        "TF_PG_TOKEN": bearer,
        "TF_PG_MODEL": model_ref,
        f"-p {VLLM_PORT}:{VLLM_PORT}": "1",
    }
    if hf_token:
        env["HF_TOKEN"] = hf_token
    onstart = (
        f"python3 -m vllm.entrypoints.openai.api_server "
        f"--model \"$TF_PG_MODEL\" --host 0.0.0.0 --port {VLLM_PORT} --api-key \"$TF_PG_TOKEN\""
    )

    try:
        vast_id = await vast.create_instance(
            offer.id,
            image=image,
            env=env,
            disk_gb=40,
            label=label,
            onstart=onstart,
        )
    except VastError as exc:
        log.warning("playground create_instance failed: %s", exc)
        raise PlaygroundError(502, GPU_NO_OFFER_MSG) from None

    # Guaranteed teardown (CLAUDE.md rule 6): if recording the session fails after renting, destroy immediately.
    committed = False
    try:
        now = _now()
        pg = PlaygroundSession(
            id=session_id,
            run_id=run.id,
            user_id=user.id,
            mode="gpu",
            status="starting",
            model_name=model_ref,
            backend_token_ciphertext=fernet.encrypt(bearer.encode()).decode(),
            vast_instance_id=vast_id,
            label=label,
            gpu_name=offer.gpu_name,
            dph_usd=offer.dph_usd,
            max_cost_usd=max_cost,
            spent_usd=0.0,
            started_at=now,
            expires_at=now + GPU_MAX_DURATION,
            last_activity_at=now,
        )
        db.add(pg)
        db.commit()
        committed = True
        return pg
    finally:
        if not committed:
            db.rollback()
            try:
                await vast.destroy_instance(vast_id)
            except Exception as exc:  # noqa: BLE001
                log.error("CRITICAL: failed to tear down playground instance %s after error: %s", vast_id, exc)


async def playground_watchdog(
    db: Session, vast: VastClient | None, *, now: datetime | None = None
) -> None:
    """Enforce idle timeouts, 15-min GPU cap, boot timeouts, live spend updates, and destroy retries."""
    now = now or _now()
    _expire_idle_cpu(db, now)

    for pg in db.scalars(
        select(PlaygroundSession).where(
            PlaygroundSession.mode == "gpu",
            PlaygroundSession.status.in_(ACTIVE_SESSION_STATES),
        )
    ).all():
        try:
            await _refresh_gpu_session(db, vast, pg, now)
        except Exception:
            log.exception("playground watchdog failed for session %s", pg.id)

    if vast is not None:
        for pg in db.scalars(
            select(PlaygroundSession).where(
                PlaygroundSession.mode == "gpu",
                PlaygroundSession.status == "destroy_failed",
                PlaygroundSession.vast_instance_id.is_not(None),
            )
        ).all():
            try:
                await vast.destroy_instance(pg.vast_instance_id)
            except Exception as exc:  # noqa: BLE001
                log.warning("playground retry destroy %s failed: %s", pg.vast_instance_id, exc)
                continue
            pg.status = "stopped"
            pg.stopped_at = now
            db.commit()


async def proxy_chat_stream(
    db: Session,
    pg: PlaygroundSession,
    messages: list[ChatMessage],
    *,
    fernet: Fernet,
) -> AsyncIterator[str]:
    """Stream SSE deltas from the session's llama.cpp or vLLM backend without exposing backend URL/token."""
    if pg.status != "ready" or not pg.backend_url:
        raise PlaygroundError(409, SESSION_NOT_READY_MSG)

    pg.last_activity_at = _now()
    db.commit()

    headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
    if pg.backend_token_ciphertext:
        token = fernet.decrypt(pg.backend_token_ciphertext.encode()).decode()
        headers["Authorization"] = f"Bearer {token}"

    payload = {
        "model": pg.model_name or "default",
        "messages": [{"role": m.role, "content": m.content} for m in messages],
        "stream": True,
    }
    url = f"{pg.backend_url.rstrip('/')}/v1/chat/completions"

    async def _gen() -> AsyncIterator[str]:
        try:
            async with (
                httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=15.0)) as http,
                http.stream("POST", url, headers=headers, json=payload) as resp,
            ):
                if resp.status_code >= 400:
                    yield f"data: {json.dumps({'error': 'Your AI could not reply right now. Please try again.'})}\n\n"
                    return
                async for raw_line in resp.aiter_lines():
                    line = raw_line.strip()
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[len("data:") :].strip()
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                    except ValueError:
                        continue
                    choices = chunk.get("choices") or []
                    if choices and isinstance(choices[0], dict):
                        delta = (choices[0].get("delta") or {}).get("content")
                        if isinstance(delta, str) and delta:
                            yield f"data: {json.dumps({'delta': delta})}\n\n"
            yield f"data: {json.dumps({'done': True})}\n\n"
        except httpx.HTTPError:
            yield f"data: {json.dumps({'error': 'Lost connection to your AI. Please try again.'})}\n\n"

    return _gen()
