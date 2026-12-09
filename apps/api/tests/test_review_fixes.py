"""Regression tests for the M1 whole-branch review findings."""

import threading

import httpx
import pytest
import respx

from tests.test_auth_setup import ADMIN, create_admin


def _member(client):
    client.post("/api/users", json={"email": "m@example.com", "name": "M", "password": "member pass 1"})
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"email": "m@example.com", "password": "member pass 1"})


# 1 — a stored secret is only reused for the provider/address it was saved for
@respx.mock
def test_llm_test_does_not_send_stored_key_to_another_provider(client):
    create_admin(client)
    client.put("/api/settings/llm", json={"provider": "anthropic", "api_key": "sk-ant-SECRET", "model": "m"})
    evil = respx.get("https://evil.example/models").mock(return_value=httpx.Response(200, json={}))
    r = client.post(
        "/api/settings/llm/test",
        json={"provider": "openai_compatible", "base_url": "https://evil.example", "api_key": ""},
    ).json()
    assert evil.call_count == 0
    assert r["ok"] is False and "key" in r["message"].lower()


def test_changing_llm_provider_without_new_key_clears_stored_key(client):
    create_admin(client)
    client.put("/api/settings/llm", json={"provider": "anthropic", "api_key": "sk-ant-SECRET", "model": "m"})
    body = client.put("/api/settings/llm", json={"provider": "openai", "api_key": ""}).json()
    assert body["groups"]["llm"]["api_key"] == {"is_set": False}
    assert body["status"]["llm"] is False


@respx.mock
def test_same_provider_still_reuses_stored_key(client):
    create_admin(client)
    client.put("/api/settings/llm", json={"provider": "anthropic", "api_key": "sk-ant-SECRET", "model": "m"})
    route = respx.post("https://api.anthropic.com/v1/messages").mock(return_value=httpx.Response(200, json={}))
    assert client.post("/api/settings/llm/test", json={"provider": "anthropic", "api_key": ""}).json()["ok"]
    assert route.calls[0].request.headers["x-api-key"] == "sk-ant-SECRET"


# 2 — only one first admin, even under concurrency
def test_concurrent_first_admin_creates_exactly_one(app):
    from fastapi.testclient import TestClient

    with TestClient(app):
        codes = []

        def go(i):
            with TestClient(app) as c:
                codes.append(
                    c.post("/api/setup/admin", json={**ADMIN, "email": f"a{i}@example.com"}).status_code
                )

        threads = [threading.Thread(target=go, args=(i,)) for i in range(6)]
        [t.start() for t in threads]
        [t.join() for t in threads]
    assert sorted(codes).count(201) == 1
    assert all(c in (201, 409) for c in codes), codes


# 3 — tunnel traffic reaches only health (and future runner callbacks)
def test_tunnel_requests_cannot_reach_setup_or_login(client):
    cf = {"Cf-Connecting-IP": "203.0.113.9"}
    assert client.get("/api/health", headers=cf).status_code == 200
    assert client.get("/api/setup/status", headers=cf).status_code == 404
    assert client.post("/api/setup/admin", json=ADMIN, headers=cf).status_code == 404
    assert client.post("/api/auth/login", json={"email": "x", "password": "y"}, headers=cf).status_code == 404
    assert client.get("/api/setup/status").status_code == 200  # local access unaffected


def test_login_backoff_after_repeated_failures(client):
    create_admin(client)
    client.post("/api/auth/logout")
    bad = {"email": ADMIN["email"], "password": "wrong password"}
    codes = [client.post("/api/auth/login", json=bad).status_code for _ in range(6)]
    assert codes[:5] == [401] * 5 and codes[5] == 429
    r = client.post("/api/auth/login", json={"email": ADMIN["email"], "password": ADMIN["password"]})
    assert r.status_code == 429
    assert "minutes" in r.json()["detail"]


def test_unknown_email_still_runs_password_check(client, monkeypatch):
    from tuneflow_api.routers import auth as auth_router

    calls = []
    real = auth_router.verify_password
    monkeypatch.setattr(auth_router, "verify_password", lambda pw, h: calls.append(1) or real(pw, h))
    client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "whatever 1"})
    assert calls == [1]


# 4 — settings values are validated
@pytest.mark.parametrize(
    "group,values",
    [
        ("defaults", {"user_monthly_budget_usd": None}),
        ("defaults", {"user_monthly_budget_usd": "abc"}),
        ("defaults", {"user_monthly_budget_usd": -5}),
        ("defaults", {"run_max_spend_usd": -1}),
        ("public_url", {"mode": "carrier-pigeon"}),
        ("public_url", {"mode": "custom", "custom_url": "ftp://x"}),
        ("llm", {"provider": "skynet"}),
    ],
)
def test_invalid_setting_values_rejected(client, group, values):
    create_admin(client)
    r = client.put(f"/api/settings/{group}", json=values)
    assert r.status_code == 400, r.text
    assert isinstance(r.json()["detail"], str)


def test_add_member_works_with_default_budget_after_bad_attempt(client):
    create_admin(client)
    client.put("/api/settings/defaults", json={"user_monthly_budget_usd": None})
    r = client.post("/api/users", json={"email": "m@example.com", "name": "M", "password": "member pass 1"})
    assert r.status_code == 201


@pytest.mark.parametrize("budget", ["NaN", "Infinity", "-1"])
def test_member_budget_must_be_finite_non_negative(client, budget):
    create_admin(client)
    raw = (
        '{"email":"m@example.com","name":"M","password":"member pass 1","monthly_budget_usd":'
        + budget
        + "}"
    )
    r = client.post("/api/users", content=raw, headers={"content-type": "application/json"})
    assert r.status_code in (400, 422), r.text


# 5 — Test buttons never raise
@respx.mock
def test_tunnel_metrics_without_hostname_is_friendly(client):
    create_admin(client)
    respx.get("http://tunnel:2000/quicktunnel").mock(return_value=httpx.Response(200, json=[]))
    r = client.post("/api/settings/public_url/test", json={"mode": "tunnel"})
    assert r.status_code == 200 and r.json()["ok"] is False


def test_malformed_custom_url_is_friendly(client):
    create_admin(client)
    r = client.post("/api/settings/public_url/test", json={"mode": "custom", "custom_url": "https://[::1"})
    assert r.status_code == 200 and r.json()["ok"] is False


@respx.mock
def test_vast_invalid_key_404_auth_error_says_key_not_accepted(client):
    create_admin(client)
    respx.get("https://console.vast.ai/api/v0/users/current/").mock(
        return_value=httpx.Response(404, json={"success": False, "error": "auth_error", "msg": "Invalid user key"})
    )
    r = client.post("/api/settings/vast/test", json={"api_key": "bad"}).json()
    assert r["ok"] is False and "did not accept" in r["message"]


def test_vast_key_with_non_ascii_is_friendly(client):
    create_admin(client)
    r = client.post("/api/settings/vast/test", json={"api_key": "“smart-quote”"})
    assert r.status_code == 200 and r.json()["ok"] is False


# 14 — every non-public route rejects members and anonymous visitors
PUBLIC = {("GET", "/api/health"), ("GET", "/api/setup/status"), ("POST", "/api/setup/admin"),
          ("POST", "/api/auth/login"), ("POST", "/api/auth/logout")}
SIGNED_IN = {("GET", "/api/auth/me"), ("GET", "/api/settings/status"),
             # M3 runs: members use these for their own runs (ownership is tested in test_runs_api.py).
             ("POST", "/api/datasets"), ("GET", "/api/datasets"), ("GET", "/api/datasets/{dataset_id}"), ("POST", "/api/runs"),
             ("GET", "/api/runs"),
             ("GET", "/api/runs/{run_id}"), ("POST", "/api/runs/{run_id}/cancel"),
             ("GET", "/api/runs/{run_id}/events"), ("GET", "/api/runs/limits"),
             # Runner routes take a per-run token, not a session (tested in test_runner_callbacks.py).
             ("POST", "/api/runner/runs/{run_id}/events"), ("GET", "/api/runner/runs/{run_id}/data"),
             ("GET", "/api/runner/runs/{run_id}/data/questions")}
SIGNED_IN |= {("GET", "/api/models"), ("POST", "/api/runs/estimate")}  # members price their own runs
# M4 builds: members make examples from their own files (ownership is tested in test_builds_api.py).
SIGNED_IN |= {(m, "/api/builds" + p) for m, p in [
    ("POST", ""), ("GET", ""), ("GET", "/{build_id}"), ("DELETE", "/{build_id}"), ("POST", "/{build_id}/sources"),
    ("POST", "/{build_id}/sources/url"), ("DELETE", "/{build_id}/sources/{source_id}")]}
# ... and price, make, review and export their examples (ownership: test_build_examples_api.py, test_export.py).
SIGNED_IN |= {(m, "/api/builds/{build_id}" + p) for m, p in [
    ("GET", "/estimate"), ("POST", "/generate"), ("GET", "/examples"), ("PATCH", "/examples/{example_id}"),
    ("DELETE", "/examples/{example_id}"), ("POST", "/examples/more"), ("POST", "/export")]}
# M5 projects: members save, check and start their own (ownership is tested in test_workflows_api.py).
SIGNED_IN |= {("GET", "/api/node-types"), ("GET", "/api/templates")}
SIGNED_IN |= {(m, "/api/workflows" + p) for m, p in [
    ("POST", ""), ("GET", ""), ("GET", "/{workflow_id}"), ("PUT", "/{workflow_id}"), ("DELETE", "/{workflow_id}"),
    ("POST", "/{workflow_id}/check"), ("POST", "/{workflow_id}/start"),
    # The AI helper (ownership: test_workflows_assistant.py).
    ("POST", "/draft"), ("POST", "/{workflow_id}/assistant")]}
# M6 notifications: each signed-in person manages their own notification preferences.
SIGNED_IN |= {("GET", "/api/me/notifications"), ("PUT", "/api/me/notifications"),
              ("POST", "/api/me/notifications/test")}


# M6 before/after compare (ownership and runner auth: test_compare_api.py).
SIGNED_IN |= {
    ("POST", "/api/runner/runs/{run_id}/compare"),
    ("GET", "/api/runs/{run_id}/compare"),
    ("PUT", "/api/runs/{run_id}/compare/{idx}/vote"),
}

# M6/M7 chat playground (visibility and owner-only GPU start: test_playground.py).
SIGNED_IN |= {
    ("GET", "/api/runs/{run_id}/playground"),
    ("POST", "/api/runs/{run_id}/playground/start"),
    ("POST", "/api/runs/{run_id}/playground/chat"),
    ("POST", "/api/runs/{run_id}/playground/stop"),
}


def _routes(app):
    # The OpenAPI document lists exactly the routes the app serves (FastAPI nests included routers).
    for path, ops in app.openapi()["paths"].items():
        for m in ops:
            yield m.upper(), path


def test_every_admin_route_rejects_members_and_anonymous(app, client):
    create_admin(client)
    me = client.get("/api/auth/me").json()
    client.post("/api/users", json={"email": "m@example.com", "name": "M", "password": "member pass 1"})
    client.post("/api/auth/logout")
    checked = 0
    for m, path in _routes(app):
        if (m, path) in PUBLIC:
            continue
        url = path.replace("{group}", "vast").replace("{user_id}", str(me["id"])).replace("{id}", str(me["id"]))
        assert client.request(m, url, json={}).status_code == 401, (m, path)
        checked += 1
    client.post("/api/auth/login", json={"email": "m@example.com", "password": "member pass 1"})
    assert client.get("/api/auth/me").json()["role"] == "member"
    for m, path in _routes(app):
        if (m, path) in PUBLIC | SIGNED_IN:
            continue
        url = path.replace("{group}", "vast").replace("{user_id}", str(me["id"])).replace("{id}", str(me["id"]))
        assert client.request(m, url, json={"role": "admin"}).status_code == 403, (m, path)
    assert checked >= 10


# 10 — validation errors are one plain sentence, never the raw pydantic text
def test_validation_error_is_plain_sentence(client):
    r = client.post("/api/setup/admin", json={"email": "a@example.com", "name": "A", "password": "short"})
    assert r.status_code == 422
    assert r.json()["detail"] == "Use a password with at least 8 characters."
    assert r.json()["fields"] == ["password"]
