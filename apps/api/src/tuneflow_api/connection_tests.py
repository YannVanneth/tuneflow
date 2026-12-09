"""'Test' buttons in the setup wizard. Each returns a friendly message."""

from typing import Any

import httpx

from tuneflow_api.core import config

TIMEOUT = 10.0


def _fail(msg: str) -> dict:
    return {"ok": False, "message": msg}


def test_vast(v: dict[str, Any]) -> dict:
    try:
        r = httpx.get(
            "https://console.vast.ai/api/v0/users/current/",
            headers={"Authorization": f"Bearer {v.get('api_key')}"},
            timeout=TIMEOUT,
        )
    except httpx.HTTPError:
        return _fail("Could not reach Vast.ai. Check your internet connection.")
    bad_key = r.status_code in (401, 403)
    if r.status_code == 404:  # Vast.ai answers an unknown key with 404 {"error": "auth_error"}
        try:
            bad_key = r.json().get("error") == "auth_error"
        except (ValueError, AttributeError):
            bad_key = False
    if bad_key:
        return _fail("Vast.ai did not accept this key. Copy it again from vast.ai → Account → API Keys.")
    if r.status_code != 200:
        return _fail(f"Vast.ai answered with an error ({r.status_code}). Try again in a minute.")
    credit = float(r.json().get("credit") or 0)
    return {"ok": True, "message": f"Connected to Vast.ai. Balance: ${credit:.2f}"}


def test_llm(v: dict[str, Any]) -> dict:
    provider, key, model = v.get("provider"), v.get("api_key"), v.get("model")
    try:
        if provider == "anthropic":
            r = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": key or "", "anthropic-version": "2023-06-01"},
                json={"model": model, "max_tokens": 5, "messages": [{"role": "user", "content": "Hi"}]},
                timeout=30,
            )
        elif provider in ("openai", "openai_compatible"):
            base = (v.get("base_url") or "https://api.openai.com/v1").rstrip("/")
            if provider == "openai":
                base = "https://api.openai.com/v1"
            r = httpx.get(f"{base}/models", headers={"Authorization": f"Bearer {key}"}, timeout=TIMEOUT)
        else:
            return _fail("Choose an AI provider.")
    except httpx.HTTPError:
        return _fail("Could not reach the AI provider. Check the address and your internet connection.")
    if r.status_code in (401, 403):
        return _fail("The AI provider did not accept this key.")
    if r.status_code == 404:
        return _fail("The model name was not found. Pick another model.")
    if r.status_code >= 400:
        return _fail("The AI provider answered with an error. Check the address and try again.")
    return {"ok": True, "message": "Connected. Training examples can be generated."}


def resolve_public_url(v: dict[str, Any]) -> str | None:
    if v.get("mode") == "custom":
        url = (v.get("custom_url") or "").strip().rstrip("/")
        return url or None
    try:
        r = httpx.get(f"{config.TUNNEL_METRICS_URL}/quicktunnel", timeout=5)
        data = r.json()
        host = data.get("hostname") if isinstance(data, dict) else None
        return f"https://{host}" if isinstance(host, str) and host else None
    except (httpx.HTTPError, ValueError):
        return None


def test_public_url(v: dict[str, Any]) -> dict:
    url = resolve_public_url(v)
    if not url:
        if v.get("mode") == "custom":
            return _fail("Enter your public address, for example https://tuneflow.example.com")
        return _fail("The built-in tunnel is not running yet. Wait a few seconds and try again.")
    try:
        r = httpx.get(f"{url}/api/health", timeout=TIMEOUT)
        if r.status_code == 200:
            return {"ok": True, "message": f"Reachable from the internet at {url}"}
    except (httpx.HTTPError, httpx.InvalidURL, ValueError):  # a malformed address is a failure, not a crash
        pass
    return _fail(f"{url} could not be reached from the internet.")


def test_google(v: dict[str, Any]) -> dict:
    cid = (v.get("client_id") or "").strip()
    if not cid.endswith(".apps.googleusercontent.com"):
        return _fail("The Client ID should end with .apps.googleusercontent.com")
    if not v.get("client_secret"):
        return _fail("Paste the Client secret too.")
    return {"ok": True, "message": "Looks good. Users can now press “Connect Google Drive”."}


def test_huggingface(v: dict[str, Any]) -> dict:
    token = v.get("fallback_token")
    if token:
        try:
            r = httpx.get(
                "https://huggingface.co/api/whoami-v2", headers={"Authorization": f"Bearer {token}"}, timeout=TIMEOUT
            )
        except httpx.HTTPError:
            return _fail("Could not reach Hugging Face.")
        if r.status_code != 200:
            return _fail("Hugging Face did not accept this token.")
        return {"ok": True, "message": f"Connected as {r.json().get('name', 'your account')}."}
    if v.get("client_id") and v.get("client_secret"):
        return {"ok": True, "message": "Looks good. Users can now press “Connect Hugging Face”."}
    return _fail("Enter the OAuth app details or paste a write token.")


def test_telegram(v: dict[str, Any]) -> dict:
    token = (v.get("bot_token") or "").strip()
    if not token:
        return _fail("Paste the Telegram bot token from @BotFather.")
    try:
        r = httpx.get(f"https://api.telegram.org/bot{token}/getMe", timeout=TIMEOUT)
    except httpx.HTTPError:
        return _fail("Could not reach Telegram. Check your internet connection.")
    if r.status_code in (401, 404):
        return _fail("Telegram did not accept this bot token. Check it in @BotFather and try again.")
    if r.status_code != 200:
        return _fail("Telegram answered with an error. Try again in a minute.")
    try:
        data = r.json()
        username = (data.get("result") or {}).get("username")
    except (ValueError, AttributeError):
        username = None
    if username:
        return {"ok": True, "message": f"Connected to Telegram bot @{username}."}
    return {"ok": True, "message": "Connected to Telegram."}


TESTERS = {
    "vast": test_vast,
    "llm": test_llm,
    "public_url": test_public_url,
    "google": test_google,
    "huggingface": test_huggingface,
    "telegram": test_telegram,
}
