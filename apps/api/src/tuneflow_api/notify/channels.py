"""Notification channel delivery with SSRF protection for user-supplied webhook/Discord URLs.

For every hop of a user-supplied URL (the first address and each redirect):
- only https:// is allowed (no http://, no file://, no redirects to http://);
- every resolved IP is checked with tuneflow_api.ingest.url_fetch.is_blocked_ip (refuses private,
  loopback, link-local, shared, multicast, reserved, and IPv4-in-IPv6 addresses);
- the connection goes to the checked IP with Host and TLS SNI set to the real host name (prevents DNS rebinding);
- total timeout is 10 s across all hops.
"""

from __future__ import annotations

import asyncio
import ipaddress
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

from tuneflow_api.ingest import url_fetch
from tuneflow_api.notify.messages import NotificationMessage

TIMEOUT_S = 10.0
MAX_REDIRECTS = 5
USER_AGENT = "TuneFlow-Notifier/1.0"
DISCORD_MAX_CONTENT = 1900


class NotifyError(Exception):
    """A plain-language delivery error safe to show to the user (never contains secrets or tokens)."""

    def __init__(self, message: str, *, blocked: bool = False):
        super().__init__(message)
        self.message = message
        self.blocked = blocked


def validate_webhook_url_syntax(url: str) -> str:
    """Quick synchronous check for saving a webhook/Discord URL. Returns cleaned URL or raises NotifyError."""
    cleaned = url.strip()
    try:
        parts = urlsplit(cleaned)
        _ = parts.port
    except ValueError:
        raise NotifyError("That doesn't look like a valid https:// web address.") from None
    scheme = parts.scheme.lower()
    if scheme != "https":
        if scheme == "http":
            raise NotifyError("Only https:// web addresses are allowed.", blocked=True)
        if not scheme or "." in scheme:
            raise NotifyError("That doesn't look like a valid https:// web address.")
        raise NotifyError("Only https:// web addresses are allowed.", blocked=True)
    try:
        name = (parts.hostname or "").encode("idna").decode("ascii") if parts.hostname else ""
    except UnicodeError:
        raise NotifyError("That doesn't look like a valid https:// web address.") from None
    host = name.rstrip(".")
    if not host:
        raise NotifyError("That doesn't look like a valid https:// web address.")
    # If the user typed a literal IP address, refuse private/loopback/link-local immediately.
    try:
        literal = ipaddress.ip_address(host.split("%", 1)[0])
    except ValueError:
        literal = None
    if literal is not None and url_fetch.is_blocked_ip(str(literal)):
        raise NotifyError("This address points to a private or local network and cannot be used.", blocked=True)
    return cleaned


def validate_telegram_chat_id(chat_id: str) -> str:
    cleaned = chat_id.strip()
    if not cleaned or any(ch.isspace() for ch in cleaned) or "/" in cleaned:
        raise NotifyError("Enter a valid Telegram chat ID (numbers, or @username with no spaces).")
    return cleaned


async def _checked_https_target(url: str) -> tuple[str, str, str]:
    """Resolve and validate a single HTTPS hop. Returns (connect_url, host_header, sni_hostname)."""
    cleaned = validate_webhook_url_syntax(url)
    parts = urlsplit(cleaned)
    name = (parts.hostname or "").encode("idna").decode("ascii")
    host = name.rstrip(".")
    port = parts.port or 443
    try:
        literal = ipaddress.ip_address(host.split("%", 1)[0])
        addresses = [str(literal)]
    except ValueError:
        try:
            addresses = await url_fetch.resolve_host(host, port)
        except (OSError, UnicodeError):
            raise NotifyError("Could not find that web address. Check the spelling and try again.") from None
    if not addresses:
        raise NotifyError("Could not find that web address. Check the spelling and try again.")
    if any(url_fetch.is_blocked_ip(a) for a in addresses):
        raise NotifyError("This address points to a private or local network and cannot be used.", blocked=True)
    ip = addresses[0]
    ip_host = f"[{ip}]" if ":" in ip else ip
    netloc = ip_host if port == 443 else f"{ip_host}:{port}"
    shown = f"[{name}]" if ":" in name else name
    host_header = shown if port == 443 else f"{shown}:{port}"
    target = urlunsplit(("https", netloc, parts.path or "/", parts.query, ""))
    return target, host_header, host


async def post_safe_https(
    url: str,
    payload: dict,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> httpx.Response:
    """POST JSON to a user-supplied HTTPS URL, checking SSRF on every hop within TIMEOUT_S."""
    try:
        async with asyncio.timeout(TIMEOUT_S):
            return await _post_safe_https(url, payload, transport=transport)
    except TimeoutError:
        raise NotifyError("The address took too long to answer. Please try again.") from None


async def _post_safe_https(
    url: str,
    payload: dict,
    *,
    transport: httpx.AsyncBaseTransport | None,
) -> httpx.Response:
    current = url.strip()
    async with httpx.AsyncClient(
        follow_redirects=False,
        timeout=TIMEOUT_S,
        trust_env=False,
        transport=transport,
    ) as client:
        for _hop in range(MAX_REDIRECTS + 1):
            target, host_header, sni = await _checked_https_target(current)
            headers = {
                "Host": host_header,
                "User-Agent": USER_AGENT,
                "Content-Type": "application/json",
            }
            try:
                request = client.build_request(
                    "POST", target, json=payload, headers=headers, extensions={"sni_hostname": sni}
                )
                response = await client.send(request, stream=True)
            except httpx.HTTPError:
                raise NotifyError("Could not reach that address. Check the URL and try again.") from None
            try:
                if response.is_redirect:
                    location = response.headers.get("location", "")
                    if not location:
                        raise NotifyError("The address returned an incomplete redirect.")
                    current = urljoin(current, location)
                    continue
                return response
            finally:
                await response.aclose()
    raise NotifyError("That address redirected too many times.")


async def send_discord(
    webhook_url: str,
    message: NotificationMessage,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> None:
    content = message.text[:DISCORD_MAX_CONTENT]
    resp = await post_safe_https(webhook_url, {"content": content}, transport=transport)
    if 200 <= resp.status_code < 300:
        return
    if resp.status_code in (401, 403, 404):
        raise NotifyError("Discord did not accept this webhook URL. Copy it again from Discord and try again.")
    raise NotifyError("Discord answered with an error. Please try again in a moment.")


async def send_webhook(
    webhook_url: str,
    message: NotificationMessage,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> None:
    resp = await post_safe_https(webhook_url, message.webhook_payload(), transport=transport)
    if 200 <= resp.status_code < 300:
        return
    raise NotifyError(f"Your webhook answered with an error ({resp.status_code}). Check the URL and try again.")


async def send_telegram(
    chat_id: str,
    message: NotificationMessage,
    *,
    bot_token: str | None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> None:
    token = (bot_token or "").strip()
    if not token:
        raise NotifyError("Telegram is not set up yet. Ask your admin to add a Telegram bot token in Settings.")
    cleaned_chat = validate_telegram_chat_id(chat_id)
    api_url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": cleaned_chat,
        "text": message.text,
        "disable_web_page_preview": True,
    }
    try:
        async with asyncio.timeout(TIMEOUT_S), httpx.AsyncClient(
            follow_redirects=False, timeout=TIMEOUT_S, trust_env=False, transport=transport
        ) as client:
            resp = await client.post(api_url, json=payload)
    except TimeoutError:
        raise NotifyError("Telegram took too long to answer. Please try again.") from None
    except httpx.HTTPError:
        raise NotifyError("Could not reach Telegram. Check your internet connection and try again.") from None
    if resp.status_code in (401, 404):
        raise NotifyError("Telegram did not accept the bot token. Ask your admin to check Settings.")
    if resp.status_code == 400:
        raise NotifyError(
            "Telegram could not send to that chat ID. Start a chat with your bot first and check the ID."
        )
    if not (200 <= resp.status_code < 300):
        raise NotifyError("Telegram answered with an error. Please try again in a moment.")
    try:
        data = resp.json()
        if isinstance(data, dict) and data.get("ok") is False:
            raise NotifyError("Telegram could not deliver the message. Check the chat ID and try again.")
    except ValueError:
        pass


async def send_notification(
    channel: str,
    target: str,
    message: NotificationMessage,
    *,
    telegram_bot_token: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> None:
    """Deliver a notification over the chosen channel. Raises NotifyError with a plain message on failure."""
    if channel == "discord":
        await send_discord(target, message, transport=transport)
    elif channel == "telegram":
        await send_telegram(target, message, bot_token=telegram_bot_token, transport=transport)
    elif channel == "webhook":
        await send_webhook(target, message, transport=transport)
    else:
        raise NotifyError("Pick a notification channel first.")
