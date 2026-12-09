"""Plain-language notification messages. Never includes secrets, tokens, or technical details."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from tuneflow_api.core.brand import PRODUCT_NAME
from tuneflow_api.models import Run
from tuneflow_api.runs.errors import describe


@dataclass(frozen=True)
class NotificationMessage:
    event: str  # "run.ready" | "run.failed" | "notification.test"
    run_id: str | None
    run_name: str
    status: str  # "ready" | "failed" | "test"
    cost_usd: float | None
    url: str | None
    title: str
    body: str
    text: str

    def webhook_payload(self) -> dict[str, Any]:
        return {
            "event": self.event,
            "run_id": self.run_id,
            "run_name": self.run_name,
            "status": self.status,
            "cost_usd": self.cost_usd,
            "url": self.url,
            "title": self.title,
            "message": self.body,
            "text": self.text,
        }


def _money(usd: float | None) -> str:
    return f"${(usd or 0.0):.2f}"


def _run_url(public_url: str | None, run_id: str) -> str | None:
    base = (public_url or "").strip().rstrip("/")
    return f"{base}/runs/{run_id}" if base else None


def build_run_message(run: Run, *, public_url: str | None = None) -> NotificationMessage:
    """Build a plain-words notification for a finished or failed run. Technical failure_detail is never used."""
    url = _run_url(public_url, run.id)
    cost = round(float(run.spent_usd or 0.0), 2)
    if run.status == "ready":
        title = f"{PRODUCT_NAME}: “{run.name}” finished"
        body = f"Your training finished and is ready to use. Cost: {_money(cost)}."
        lines = [title, body]
        if url:
            lines.append(f"Open it here: {url}")
        return NotificationMessage(
            event="run.ready",
            run_id=run.id,
            run_name=run.name,
            status="ready",
            cost_usd=cost,
            url=url,
            title=title,
            body=body,
            text="\n".join(lines),
        )

    failure = describe(run.failure_code or "unknown", detail=None, is_admin=False)
    title = f"{PRODUCT_NAME}: “{run.name}” did not finish"
    body = f"{failure.title}. {failure.message} Cost so far: {_money(cost)}."
    lines = [title, body]
    if url:
        lines.append(f"View details: {url}")
    return NotificationMessage(
        event="run.failed",
        run_id=run.id,
        run_name=run.name,
        status="failed",
        cost_usd=cost,
        url=url,
        title=title,
        body=body,
        text="\n".join(lines),
    )


def build_test_message(*, public_url: str | None = None) -> NotificationMessage:
    """Plain-words test message sent by POST /api/me/notifications/test."""
    base = (public_url or "").strip().rstrip("/") or None
    title = f"{PRODUCT_NAME}: Test notification"
    body = (
        f"This is a test message from {PRODUCT_NAME}. "
        "You'll get a message like this when a training finishes or fails."
    )
    lines = [title, body]
    if base:
        lines.append(base)
    return NotificationMessage(
        event="notification.test",
        run_id=None,
        run_name="Test",
        status="test",
        cost_usd=None,
        url=base,
        title=title,
        body=body,
        text="\n".join(lines),
    )
