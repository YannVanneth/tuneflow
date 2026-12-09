"""Notification preferences (encrypted at rest) and delivery orchestration."""

from __future__ import annotations

import asyncio
import logging
from typing import Literal

import httpx
from cryptography.fernet import InvalidToken
from sqlalchemy.orm import Session

from tuneflow_api.connection_tests import resolve_public_url
from tuneflow_api.core.instance_key import InstanceKeys
from tuneflow_api.models import NotifyPref, Run
from tuneflow_api.notify.channels import (
    NotifyError,
    send_notification,
    validate_telegram_chat_id,
    validate_webhook_url_syntax,
)
from tuneflow_api.notify.messages import build_run_message, build_test_message
from tuneflow_api.settings_service import SettingsService

log = logging.getLogger(__name__)

Channel = Literal["none", "discord", "telegram", "webhook"]
VALID_CHANNELS = ("none", "discord", "telegram", "webhook")

SUCCESS_MESSAGES: dict[str, str] = {
    "discord": "Test message sent. Check your Discord channel.",
    "telegram": "Test message sent. Check your Telegram chat.",
    "webhook": "Test message sent. Your webhook accepted it.",
}


def decrypt_target(keys: InstanceKeys, pref: NotifyPref | None) -> str | None:
    if pref is None or not pref.target_ciphertext:
        return None
    try:
        return keys.fernet.decrypt(pref.target_ciphertext.encode()).decode()
    except InvalidToken:
        return None


def get_prefs_view(db: Session, settings: SettingsService, keys: InstanceKeys, user_id: int) -> dict:
    """Public view of one person's notification preferences. The target secret is never returned."""
    pref = db.get(NotifyPref, user_id)
    channel = pref.channel if pref is not None and pref.channel in VALID_CHANNELS else "none"
    target_set = channel != "none" and decrypt_target(keys, pref) is not None
    return {
        "channel": channel,
        "target": {"is_set": target_set},
        "on_done": pref.on_done if pref is not None else True,
        "on_failed": pref.on_failed if pref is not None else True,
        "telegram_configured": settings.is_configured("telegram"),
    }


def save_prefs(
    db: Session,
    keys: InstanceKeys,
    user_id: int,
    *,
    channel: str,
    target: str | None = None,
    on_done: bool = True,
    on_failed: bool = True,
) -> NotifyPref:
    """Validate and save notification preferences. Blank target keeps the stored one only when the channel
    is unchanged; changing channels or turning notifications off clears the previous ciphertext."""
    if channel not in VALID_CHANNELS:
        raise NotifyError("Choose one of the offered notification channels.")

    pref = db.get(NotifyPref, user_id)
    prev_channel = pref.channel if pref is not None else "none"
    if pref is None:
        pref = NotifyPref(user_id=user_id)

    cleaned_target = (target or "").strip()
    if channel == "none":
        pref.target_ciphertext = None
    elif cleaned_target:
        if channel in ("discord", "webhook"):
            cleaned_target = validate_webhook_url_syntax(cleaned_target)
        elif channel == "telegram":
            cleaned_target = validate_telegram_chat_id(cleaned_target)
        pref.target_ciphertext = keys.fernet.encrypt(cleaned_target.encode()).decode()
    elif channel != prev_channel:
        pref.target_ciphertext = None

    pref.channel = channel
    pref.on_done = bool(on_done)
    pref.on_failed = bool(on_failed)
    db.add(pref)
    db.commit()
    db.refresh(pref)
    return pref


async def _safe_public_url(settings: SettingsService) -> str | None:
    try:
        return await asyncio.to_thread(resolve_public_url, settings.get_group("public_url"))
    except Exception:  # noqa: BLE001 - still deliver the notification even if tunnel lookup fails
        return None


async def send_test_notification(
    db: Session,
    settings: SettingsService,
    keys: InstanceKeys,
    user_id: int,
    *,
    channel: str | None = None,
    target: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict:
    """Send a test notification and return {ok, message} with a plain sentence shown verbatim."""
    pref = db.get(NotifyPref, user_id)
    saved_channel = pref.channel if pref is not None else "none"
    use_channel = channel if channel is not None else saved_channel

    if use_channel not in VALID_CHANNELS or use_channel == "none":
        return {"ok": False, "message": "Pick a notification channel first."}

    cleaned_target = (target or "").strip()
    if cleaned_target:
        use_target = cleaned_target
    elif use_channel == saved_channel:
        use_target = decrypt_target(keys, pref) or ""
    else:
        use_target = ""

    if not use_target:
        if use_channel == "telegram":
            return {"ok": False, "message": "Enter your Telegram chat ID first."}
        return {"ok": False, "message": "Paste a webhook URL first."}

    public_url = await _safe_public_url(settings)
    msg = build_test_message(public_url=public_url)
    bot_token = settings.get("telegram.bot_token") if use_channel == "telegram" else None
    try:
        await send_notification(
            use_channel,
            use_target,
            msg,
            telegram_bot_token=bot_token,
            transport=transport,
        )
    except NotifyError as exc:
        return {"ok": False, "message": exc.message}
    except Exception:
        log.exception("test notification for user %s failed unexpectedly", user_id)
        return {"ok": False, "message": "Something went wrong while testing. Please try again."}
    return {"ok": True, "message": SUCCESS_MESSAGES[use_channel]}


async def notify_run_ended(
    db: Session,
    settings: SettingsService,
    keys: InstanceKeys,
    run_id: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> bool:
    """Deliver a run-ended notification if the run's owner opted in. Never raises."""
    run = db.get(Run, run_id)
    if run is None or run.status not in ("ready", "failed"):
        return False
    pref = db.get(NotifyPref, run.user_id)
    if pref is None or pref.channel not in ("discord", "telegram", "webhook"):
        return False
    if run.status == "ready" and not pref.on_done:
        return False
    if run.status == "failed" and not pref.on_failed:
        return False
    target = decrypt_target(keys, pref)
    if not target:
        return False

    public_url = await _safe_public_url(settings)
    msg = build_run_message(run, public_url=public_url)
    bot_token = settings.get("telegram.bot_token") if pref.channel == "telegram" else None
    try:
        await send_notification(
            pref.channel,
            target,
            msg,
            telegram_bot_token=bot_token,
            transport=transport,
        )
        return True
    except NotifyError as exc:
        log.warning("notification for run %s (%s) was not delivered: %s", run_id, pref.channel, exc.message)
        return False
    except Exception as exc:  # noqa: BLE001 - never let a notification error affect anything
        log.warning("notification for run %s (%s) failed: %s", run_id, pref.channel, type(exc).__name__)
        return False
