"""Tests for M6 "Tell me when done" notifications: channels, SSRF, prefs, test endpoint, finalize hook."""

import asyncio
import json

import httpx
import pytest
import respx

from tests.helpers_runs import make_dataset, make_run, make_user
from tuneflow_api.ingest import url_fetch
from tuneflow_api.models import AppSetting, Run
from tuneflow_api.runs import lifecycle
from tuneflow_api.settings_service import SettingsService

PUBLIC = "93.184.216.34"


@pytest.fixture()
def dns(monkeypatch):
    table: dict[str, list[str]] = {
        "hooks.example.com": [PUBLIC],
        "discord.com": [PUBLIC],
        "other.example.com": [PUBLIC],
    }

    async def fake_resolve(host: str, port: int) -> list[str]:
        if host not in table:
            raise OSError("no such host")
        return table[host]

    monkeypatch.setattr(url_fetch, "resolve_host", fake_resolve)
    return table


def _setup_admin(client):
    r = client.post(
        "/api/setup/admin",
        json={"email": "admin@example.com", "name": "Admin", "password": "password123"},
    )
    assert r.status_code in (200, 201), r.text
    r = client.post("/api/setup/complete")
    assert r.status_code == 200, r.text


def _login(client, email="admin@example.com", password="password123"):
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text


# --- Settings group "telegram" ---------------------------------------------------------------------


def test_telegram_settings_group_encrypts_and_masks_bot_token(app, db):
    svc = SettingsService(db, app.state.keys)
    assert svc.get_group("telegram") == {"bot_token": {"is_set": False}}
    assert svc.status()["telegram"] is False

    svc.set_group("telegram", {"bot_token": "123456:ABC-secret-token"})
    row = db.get(AppSetting, "telegram.bot_token")
    assert row is not None and row.is_secret
    assert "ABC-secret-token" not in (row.ciphertext or "")
    assert row.value is None
    assert svc.get_group("telegram") == {"bot_token": {"is_set": True}}
    assert svc.get("telegram.bot_token") == "123456:ABC-secret-token"
    assert svc.status()["telegram"] is True

    # Blank keeps current
    svc.set_group("telegram", {"bot_token": ""})
    assert svc.get("telegram.bot_token") == "123456:ABC-secret-token"


# --- Channel payloads & message text ---------------------------------------------------------------


@respx.mock
def test_discord_channel_payload_and_message(dns, app, db, data_dir):
    from tuneflow_api.notify.channels import send_notification
    from tuneflow_api.notify.messages import build_run_message

    user = make_user(db)
    ds = make_dataset(db, user, data_dir)
    run = make_run(db, user, ds, status="ready")
    run.name = "Support Helper"
    run.spent_usd = 0.85
    db.commit()

    route = respx.post(f"https://{PUBLIC}/api/webhooks/123/secret").mock(return_value=httpx.Response(204))
    msg = build_run_message(run, public_url="https://tf.example.com")
    asyncio.run(send_notification("discord", "https://discord.com/api/webhooks/123/secret", msg))

    assert route.called
    req = route.calls.last.request
    assert req.headers["host"] == "discord.com"
    assert req.extensions.get("sni_hostname") == "discord.com"
    body = json.loads(req.content)
    assert "Support Helper" in body["content"]
    assert "$0.85" in body["content"]
    assert f"https://tf.example.com/runs/{run.id}" in body["content"]


@respx.mock
def test_telegram_channel_payload_and_error_hides_token(app, db, data_dir):
    from tuneflow_api.notify.channels import NotifyError, send_notification
    from tuneflow_api.notify.messages import build_run_message

    user = make_user(db)
    ds = make_dataset(db, user, data_dir)
    run = make_run(db, user, ds, status="ready")
    run.name = "Brand Voice"
    run.spent_usd = 1.20
    db.commit()

    token = "999999:SUPER-SECRET-BOT-TOKEN"
    route = respx.post(f"https://api.telegram.org/bot{token}/sendMessage").mock(
        return_value=httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})
    )
    msg = build_run_message(run, public_url="https://tf.example.com")
    asyncio.run(send_notification("telegram", "5551234", msg, telegram_bot_token=token))

    assert route.called
    body = json.loads(route.calls.last.request.content)
    assert body["chat_id"] == "5551234"
    assert "Brand Voice" in body["text"]
    assert "$1.20" in body["text"]
    assert f"https://tf.example.com/runs/{run.id}" in body["text"]

    # Error never leaks bot token
    respx.post(f"https://api.telegram.org/bot{token}/sendMessage").mock(return_value=httpx.Response(401))
    with pytest.raises(NotifyError) as exc:
        asyncio.run(send_notification("telegram", "5551234", msg, telegram_bot_token=token))
    assert token not in exc.value.message


@respx.mock
def test_webhook_channel_payload_and_failure_uses_describe_without_technical_detail(dns, app, db, data_dir):
    from tuneflow_api.notify.channels import send_notification
    from tuneflow_api.notify.messages import build_run_message

    user = make_user(db)
    ds = make_dataset(db, user, data_dir)
    run = make_run(db, user, ds, status="failed")
    run.name = "FAQ Bot"
    run.spent_usd = 0.33
    run.failure_code = "out_of_memory"
    run.failure_detail = "CUDA OOM at torch/csrc/alloc.cpp:999 token=sk-secret"
    db.commit()

    route = respx.post(f"https://{PUBLIC}/notify").mock(return_value=httpx.Response(200, json={"received": True}))
    msg = build_run_message(run, public_url="https://tf.example.com")
    asyncio.run(send_notification("webhook", "https://hooks.example.com/notify", msg))

    assert route.called
    body = json.loads(route.calls.last.request.content)
    assert body["event"] == "run.failed"
    assert body["run_id"] == run.id
    assert body["run_name"] == "FAQ Bot"
    assert body["status"] == "failed"
    assert body["cost_usd"] == 0.33
    assert body["url"] == f"https://tf.example.com/runs/{run.id}"
    assert "The GPU ran out of memory" in body["text"]
    assert "CUDA OOM" not in body["text"]
    assert "sk-secret" not in json.dumps(body)


# --- SSRF refusals ---------------------------------------------------------------------------------


@respx.mock
@pytest.mark.parametrize("bad_url", [
    "http://hooks.example.com/notify",
    "https://127.0.0.1/hook",
    "https://10.0.0.5/hook",
    "https://169.254.169.254/latest/meta-data/",
    "https://192.168.1.10/hook",
    "https://[::1]:8443/hook",
    "https://[::ffff:127.0.0.1]/hook",
    "ftp://hooks.example.com/hook",
    "file:///etc/passwd",
])
def test_ssrf_direct_refusals(dns, bad_url):
    from tuneflow_api.notify.channels import NotifyError, send_notification
    from tuneflow_api.notify.messages import build_test_message

    with pytest.raises(NotifyError) as exc:
        asyncio.run(send_notification("webhook", bad_url, build_test_message()))
    assert exc.value.blocked


@respx.mock
def test_ssrf_dns_private_and_mixed_refused(dns):
    from tuneflow_api.notify.channels import NotifyError, send_notification
    from tuneflow_api.notify.messages import build_test_message

    dns["internal.example"] = ["10.0.0.8"]
    dns["mixed.example"] = [PUBLIC, "192.168.0.2"]

    for host in ("internal.example", "mixed.example"):
        with pytest.raises(NotifyError) as exc:
            asyncio.run(send_notification("discord", f"https://{host}/webhook", build_test_message()))
        assert exc.value.blocked


@respx.mock
def test_ssrf_redirects_to_http_or_private_refused(dns):
    from tuneflow_api.notify.channels import NotifyError, send_notification
    from tuneflow_api.notify.messages import build_test_message

    dns["localhost"] = ["127.0.0.1"]
    respx.post(f"https://{PUBLIC}/to-http").mock(
        return_value=httpx.Response(307, headers={"location": "http://hooks.example.com/final"})
    )
    respx.post(f"https://{PUBLIC}/to-local").mock(
        return_value=httpx.Response(307, headers={"location": "https://localhost/admin"})
    )
    respx.post(f"https://{PUBLIC}/to-meta").mock(
        return_value=httpx.Response(302, headers={"location": "https://169.254.169.254/latest"})
    )

    for path in ("/to-http", "/to-local", "/to-meta"):
        with pytest.raises(NotifyError) as exc:
            asyncio.run(send_notification("webhook", f"https://hooks.example.com{path}", build_test_message()))
        assert exc.value.blocked


def test_webhook_timeout_enforced(dns, monkeypatch):
    from tuneflow_api.notify import channels
    from tuneflow_api.notify.messages import build_test_message

    monkeypatch.setattr(channels, "TIMEOUT_S", 0.15)

    class SlowTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            await asyncio.sleep(1.0)
            return httpx.Response(200)

    with pytest.raises(channels.NotifyError) as exc:
        asyncio.run(channels.send_notification(
            "webhook", "https://hooks.example.com/slow", build_test_message(), transport=SlowTransport()
        ))
    assert not exc.value.blocked


# --- API routes: GET/PUT /api/me/notifications & POST /api/me/notifications/test -------------------


def test_prefs_routes_encrypt_and_never_return_target(client, app):
    from tuneflow_api.models import NotifyPref

    _setup_admin(client)
    # Default prefs
    r = client.get("/api/me/notifications")
    assert r.status_code == 200
    assert r.json() == {
        "channel": "none",
        "target": {"is_set": False},
        "on_done": True,
        "on_failed": True,
        "telegram_configured": False,
    }

    # Save Discord webhook
    secret_url = "https://discord.com/api/webhooks/999/very-secret-token"
    r = client.put("/api/me/notifications", json={
        "channel": "discord",
        "target": secret_url,
        "on_done": True,
        "on_failed": False,
    })
    assert r.status_code == 200
    data = r.json()
    assert data["channel"] == "discord"
    assert data["target"] == {"is_set": True}
    assert data["on_done"] is True
    assert data["on_failed"] is False
    assert secret_url not in r.text

    # Stored encrypted in DB
    db = app.state.session_factory()
    pref = db.query(NotifyPref).first()
    assert pref is not None
    assert pref.target_ciphertext is not None
    assert secret_url not in pref.target_ciphertext
    db.close()

    # Blank target on same channel keeps saved target
    r = client.put("/api/me/notifications", json={
        "channel": "discord",
        "target": "",
        "on_done": True,
        "on_failed": True,
    })
    assert r.status_code == 200
    assert r.json()["target"] == {"is_set": True}
    assert secret_url not in r.text

    # Changing channel with blank target clears old target
    r = client.put("/api/me/notifications", json={
        "channel": "webhook",
        "target": "",
        "on_done": True,
        "on_failed": True,
    })
    assert r.status_code == 200
    assert r.json()["target"] == {"is_set": False}

    # HTTP URL rejected on save
    r = client.put("/api/me/notifications", json={
        "channel": "webhook",
        "target": "http://hooks.example.com/notify",
    })
    assert r.status_code == 400


@respx.mock
def test_notifications_test_endpoint_messages(client, dns):
    _setup_admin(client)

    # No channel picked
    r = client.post("/api/me/notifications/test", json={})
    assert r.status_code == 200
    assert r.json()["ok"] is False
    assert "channel" in r.json()["message"].lower()

    # Telegram without bot token configured
    r = client.post("/api/me/notifications/test", json={"channel": "telegram", "target": "12345"})
    assert r.status_code == 200
    assert r.json()["ok"] is False
    assert "admin" in r.json()["message"].lower()

    # SSRF refused cleanly with plain message
    r = client.post("/api/me/notifications/test", json={"channel": "webhook", "target": "https://127.0.0.1/hook"})
    assert r.status_code == 200
    assert r.json()["ok"] is False
    assert "private" in r.json()["message"].lower() or "local" in r.json()["message"].lower()

    # Discord test succeeds
    respx.post(f"https://{PUBLIC}/api/webhooks/1/tok").mock(return_value=httpx.Response(204))
    r = client.post("/api/me/notifications/test", json={
        "channel": "discord",
        "target": "https://discord.com/api/webhooks/1/tok",
    })
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert "discord" in r.json()["message"].lower()


# --- Finalize hook & worker job --------------------------------------------------------------------


def test_finalize_enqueues_once_and_never_fails_on_enqueue_error(app, db, data_dir, monkeypatch):
    user = make_user(db)
    ds = make_dataset(db, user, data_dir)
    run = make_run(db, user, ds, status="training")

    enqueued: list[str] = []
    monkeypatch.setattr(lifecycle, "enqueue_notify", lambda run_id: enqueued.append(run_id))

    assert lifecycle.finalize(db, run, "ready") is True
    assert enqueued == [run.id]

    # Second finalize is a no-op and must not enqueue again
    assert lifecycle.finalize(db, run, "failed", "unknown") is False
    assert enqueued == [run.id]

    # Cancelled run does not enqueue a notification
    run_c = make_run(db, user, ds, run_id="run_cancel", status="training")
    assert lifecycle.finalize(db, run_c, "cancelled") is True
    assert enqueued == [run.id]

    # Failing enqueue never breaks finalize
    run_f = make_run(db, user, ds, run_id="run_fail", status="training")

    def boom(_run_id: str) -> None:
        raise RuntimeError("redis down")

    monkeypatch.setattr(lifecycle, "enqueue_notify", boom)
    assert lifecycle.finalize(db, run_f, "failed", "out_of_memory") is True
    db.refresh(run_f)
    assert run_f.status == "failed"
    assert run_f.failure_code == "out_of_memory"


@respx.mock
def test_worker_notify_run_and_failing_channel_never_affects_run(app, db, data_dir, dns):
    from tuneflow_api import worker
    from tuneflow_api.notify.service import save_prefs

    names = {getattr(f, "name", None) or f.__name__ for f in worker.WorkerSettings.functions}
    assert "notify_run" in names

    user = make_user(db)
    ds = make_dataset(db, user, data_dir)
    run = make_run(db, user, ds, status="ready")
    run.name = "Invoice Reader"
    run.spent_usd = 0.50
    db.commit()

    save_prefs(db, app.state.keys, user.id, channel="webhook", target="https://hooks.example.com/ok",
               on_done=True, on_failed=True)

    ctx = {"session_factory": app.state.session_factory, "keys": app.state.keys}

    # Failing channel (500) must not raise and must leave run intact
    respx.post(f"https://{PUBLIC}/ok").mock(return_value=httpx.Response(500))
    asyncio.run(worker.notify_run(ctx, run.id))
    db.expire_all()
    still = db.get(Run, run.id)
    assert still.status == "ready"
    assert still.spent_usd == 0.50

    # Succeeding channel sends once
    route = respx.post(f"https://{PUBLIC}/ok").mock(return_value=httpx.Response(200))
    asyncio.run(worker.notify_run(ctx, run.id))
    assert route.called

    # Toggled off skips delivery
    save_prefs(db, app.state.keys, user.id, channel="webhook", target="https://hooks.example.com/ok",
               on_done=False, on_failed=True)
    calls_before = route.call_count
    asyncio.run(worker.notify_run(ctx, run.id))
    assert route.call_count == calls_before


@respx.mock
def test_admin_telegram_settings_route_and_member_denied(client):
    _setup_admin(client)
    respx.get("https://api.telegram.org/bot111:tok/getMe").mock(
        return_value=httpx.Response(200, json={"ok": True, "result": {"username": "tf_notify_bot"}})
    )
    r = client.put("/api/settings/telegram", json={"bot_token": "111:tok"})
    assert r.status_code == 200
    assert r.json()["groups"]["telegram"] == {"bot_token": {"is_set": True}}
    assert "111:tok" not in r.text

    t = client.post("/api/settings/telegram/test", json={})
    assert t.status_code == 200
    assert t.json() == {"ok": True, "message": "Connected to Telegram bot @tf_notify_bot."}

    # Create a member and verify they cannot edit admin telegram settings
    m = client.post("/api/users", json={
        "email": "member@example.com", "name": "Member", "password": "password123", "role": "member"
    })
    assert m.status_code in (200, 201), m.text
    _login(client, "member@example.com", "password123")
    assert client.put("/api/settings/telegram", json={"bot_token": "222:bad"}).status_code == 403
    # Member can see telegram_configured=True in their own notifications view without seeing the token
    me_notif = client.get("/api/me/notifications")
    assert me_notif.status_code == 200
    assert me_notif.json()["telegram_configured"] is True
    assert "111:tok" not in me_notif.text


def test_webhook_delivery_streams_and_does_not_buffer_huge_body(dns, db, data_dir):
    from tuneflow_api.notify.channels import send_webhook
    from tuneflow_api.notify.messages import build_run_message

    user = make_user(db)
    ds = make_dataset(db, user, data_dir)
    run = make_run(db, user, ds, status="ready")
    msg = build_run_message(run, public_url="https://tf.example.com")

    state = {"bytes_read": 0, "closed": False}

    class HugeStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            chunk = b"x" * 65_536
            for _ in range(100):  # 6.4 MB
                state["bytes_read"] += len(chunk)
                yield chunk

        async def aclose(self) -> None:
            state["closed"] = True

    class HugeTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, stream=HugeStream())

    asyncio.run(send_webhook("https://hooks.example.com/big", msg, transport=HugeTransport()))
    assert state["bytes_read"] <= 4096
    assert state["closed"] is True
