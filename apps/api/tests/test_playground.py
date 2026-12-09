"""Tests for the chat playground (M6 CPU GGUF + M7 Fast chat GPU).

Covers:
- GGUF cache: download once, reuse, LRU eviction under size cap
- CPU model size limit (CPU_MAX_MODEL_SIZE_B) and missing-GGUF handling
- Session lifecycle: start, status, idle auto-stop (10 min), manual stop, one-at-a-time CPU lock
- GPU session: price preview, budget refusal, monthly budget accounting/hold, teardown on stop/error/timeout
- Orphan sweep coverage for labeled playground instances (tuneflow-<install>-pg_*)
- Authz: run visibility, owner-only GPU start, no host/token leakage to the browser
- Streaming chat proxy against a fake OpenAI-compatible SSE backend (respx)
"""

from __future__ import annotations

import json
import os
import time
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx

from tests.fakes.vast import FakeVast, make_offer
from tests.helpers_runs import (
    add_member,
    connect_vast,
    login,
    login_admin,
    make_dataset,
    make_run,
    setup_admin,
)
from tuneflow_api.core.instance_key import install_id as install_id_for
from tuneflow_api.models import Artifact
from tuneflow_api.playground import cache as playground_cache
from tuneflow_api.routers.estimates import get_vast as vast_dep
from tuneflow_api.runs import budget, lifecycle

PUBLIC_HF_IP = "93.184.216.34"


@pytest.fixture(autouse=True)
def _playground_dns(monkeypatch):
    table: dict[str, list[str]] = {
        "huggingface.co": [PUBLIC_HF_IP],
        "cdn-lfs.hf.co": [PUBLIC_HF_IP],
        "drive.google.com": [PUBLIC_HF_IP],
        "private.hf.co": ["127.0.0.1"],
    }

    def fake_resolve(host: str, port: int) -> list[str]:
        if host not in table:
            raise OSError(f"unmocked host {host}")
        return table[host]

    monkeypatch.setattr(playground_cache, "resolve_host", fake_resolve)
    return table


def _ready_run(
    db,
    user,
    data_dir,
    *,
    run_id: str = "run_chat",
    model_id: str = "llama-3.2-3b",
    hf_repo: str | None = "alice/support-bot",
    gguf_uri: str | None = "https://huggingface.co/alice/support-bot/resolve/main/model-q4_k_m.gguf",
):
    ds = make_dataset(db, user, data_dir, ds_id=f"ds_{run_id}")
    run = make_run(
        db,
        user,
        ds,
        run_id=run_id,
        status="ready",
        hf_repo=hf_repo,
        spent_usd=0.50,
    )
    run.model_id = model_id
    db.commit()
    if gguf_uri:
        db.add(
            Artifact(
                run_id=run.id,
                kind="gguf",
                uri=gguf_uri,
                size_bytes=2048,
                meta_json=json.dumps({"output": "hf_hub", "filename": "model-q4_k_m.gguf"}),
            )
        )
        db.commit()
    return run


def _set_vast(app, vast: FakeVast):
    async def _override():
        yield vast

    app.dependency_overrides[vast_dep] = _override


# --- 1. Cache: download once + LRU eviction -------------------------------------------------------


@respx.mock
def test_gguf_cache_downloads_once_and_evicts_lru(tmp_path):
    from tuneflow_api.playground.cache import ensure_cached_gguf

    cache_dir = tmp_path / "playground"
    route_a = respx.get(f"https://{PUBLIC_HF_IP}/alice/a/resolve/main/a.gguf").mock(
        return_value=httpx.Response(200, content=b"A" * 60)
    )
    route_b = respx.get(f"https://{PUBLIC_HF_IP}/alice/b/resolve/main/b.gguf").mock(
        return_value=httpx.Response(200, content=b"B" * 60)
    )
    route_c = respx.get(f"https://{PUBLIC_HF_IP}/alice/c/resolve/main/c.gguf").mock(
        return_value=httpx.Response(200, content=b"C" * 60)
    )

    # First download hits the network; second reuses cached file.
    p_a = ensure_cached_gguf(
        cache_dir, "run_a", "https://huggingface.co/alice/a/resolve/main/a.gguf", max_bytes=120
    )
    assert p_a.exists() and p_a.read_bytes() == b"A" * 60
    assert route_a.call_count == 1

    p_a_again = ensure_cached_gguf(
        cache_dir, "run_a", "https://huggingface.co/alice/a/resolve/main/a.gguf", max_bytes=120
    )
    assert p_a_again == p_a
    assert route_a.call_count == 1

    # Add B (total 120 bytes, fits). Make A newer than B so B is LRU.
    p_b = ensure_cached_gguf(
        cache_dir, "run_b", "https://huggingface.co/alice/b/resolve/main/b.gguf", max_bytes=120
    )
    assert p_a.exists() and p_b.exists()
    now = time.time()
    os.utime(p_b, (now - 100, now - 100))
    os.utime(p_a, (now - 10, now - 10))

    # Add C (would be 180 > 120): LRU (B) must be evicted, A and C remain.
    p_c = ensure_cached_gguf(
        cache_dir, "run_c", "https://huggingface.co/alice/c/resolve/main/c.gguf", max_bytes=120
    )
    assert p_c.exists()
    assert p_a.exists()
    assert not p_b.exists()
    assert route_b.call_count == 1 and route_c.call_count == 1


# --- 2. CPU size limit & eligibility --------------------------------------------------------------


def test_size_limit_refuses_large_models_for_cpu(app, client, db, data_dir):
    from tuneflow_api.playground.schemas import CPU_MAX_MODEL_SIZE_B

    assert 3.2 <= CPU_MAX_MODEL_SIZE_B < 7.0

    setup_admin(client)
    connect_vast(client)
    vast = FakeVast(offers=[make_offer(1, "RTX 4090", 24, 0.40)])
    _set_vast(app, vast)

    user = db.query(__import__("tuneflow_api.models", fromlist=["User"]).User).first()
    big = _ready_run(db, user, data_dir, run_id="run_big", model_id="qwen-2.5-7b")

    st = client.get(f"/api/runs/{big.id}/playground")
    assert st.status_code == 200, st.text
    body = st.json()
    assert body["cpu"]["available"] is False
    assert body["cpu"]["reason"]
    assert body["gpu"]["available"] is True
    assert body["gpu"]["price_usd"] > 0

    # Attempting to start CPU anyway is refused with a plain reason.
    r = client.post(f"/api/runs/{big.id}/playground/start", json={"mode": "cpu"})
    assert r.status_code == 400
    assert "fast chat" in r.json()["detail"].lower() or "too large" in r.json()["detail"].lower()


def test_missing_gguf_makes_cpu_unavailable(app, client, db, data_dir):
    setup_admin(client)
    connect_vast(client)
    _set_vast(app, FakeVast(offers=[make_offer(1, "RTX 4090", 24, 0.40)]))

    user = db.query(__import__("tuneflow_api.models", fromlist=["User"]).User).first()
    run = _ready_run(db, user, data_dir, run_id="run_nogguf", model_id="llama-3.2-3b", gguf_uri=None)

    body = client.get(f"/api/runs/{run.id}/playground").json()
    assert body["cpu"]["available"] is False
    assert body["cpu"]["reason"]
    assert body["gpu"]["available"] is True


# --- 3. CPU session lifecycle, one-at-a-time lock, 10-min idle auto-stop --------------------------


@respx.mock
def test_cpu_session_lifecycle_one_at_a_time_and_idle_stop(app, client, db, data_dir):
    from tuneflow_api.models import PlaygroundSession, User
    from tuneflow_api.playground.service import playground_watchdog

    setup_admin(client)
    m_id = add_member(client, "member@example.com", budget=20.0)
    _set_vast(app, FakeVast())

    admin = db.query(User).filter(User.role == "admin").one()
    member = db.get(User, m_id)
    run_a = _ready_run(db, admin, data_dir, run_id="run_cpu_a")
    run_b = _ready_run(db, member, data_dir, run_id="run_cpu_b")

    respx.get(f"https://{PUBLIC_HF_IP}/alice/support-bot/resolve/main/model-q4_k_m.gguf").mock(
        return_value=httpx.Response(200, content=b"GGUF-FAKE-BYTES")
    )

    # Admin starts CPU chat on run_a.
    r = client.post(f"/api/runs/{run_a.id}/playground/start", json={"mode": "cpu"})
    assert r.status_code == 200, r.text
    st = r.json()
    assert st["session"]["mode"] == "cpu"
    assert st["session"]["status"] == "ready"
    # Backend URL/token must never leak to browser.
    assert "backend_url" not in st["session"]
    assert "backend_token" not in st["session"]

    # Member tries to start CPU chat on run_b while admin is chatting -> plain busy message.
    login(client, "member@example.com")
    busy = client.post(f"/api/runs/{run_b.id}/playground/start", json={"mode": "cpu"})
    assert busy.status_code == 409
    assert "Someone else is chatting, wait a moment" in busy.json()["detail"]

    # Status on run_b also reflects cpu_busy.
    st_b = client.get(f"/api/runs/{run_b.id}/playground").json()
    assert st_b["cpu"]["busy"] is True

    # Simulate 11 minutes idle -> watchdog auto-stops admin's CPU session.
    pg = db.query(PlaygroundSession).filter(PlaygroundSession.run_id == run_a.id).one()
    pg.last_activity_at = datetime.now(UTC) - timedelta(minutes=11)
    db.commit()

    import asyncio

    asyncio.run(playground_watchdog(db, None))
    db.refresh(pg)
    assert pg.status == "stopped"

    # Now member can start CPU chat on run_b, and then stop it manually.
    r2 = client.post(f"/api/runs/{run_b.id}/playground/start", json={"mode": "cpu"})
    assert r2.status_code == 200, r2.text
    assert r2.json()["session"]["status"] == "ready"

    stopped = client.post(f"/api/runs/{run_b.id}/playground/stop")
    assert stopped.status_code == 200
    assert stopped.json()["session"] is None


# --- 4. Streaming chat proxy ----------------------------------------------------------------------


@respx.mock
def test_chat_streaming_proxy_with_fake_backend(app, client, db, data_dir):
    from tuneflow_api.core import config
    from tuneflow_api.models import User

    setup_admin(client)
    _set_vast(app, FakeVast())
    admin = db.query(User).filter(User.role == "admin").one()
    run = _ready_run(db, admin, data_dir, run_id="run_stream")

    respx.get(f"https://{PUBLIC_HF_IP}/alice/support-bot/resolve/main/model-q4_k_m.gguf").mock(
        return_value=httpx.Response(200, content=b"GGUF-FAKE-BYTES")
    )
    sse_payload = (
        'data: {"choices":[{"delta":{"content":"Hello"}}]}\n\n'
        'data: {"choices":[{"delta":{"content":" world!"}}]}\n\n'
        "data: [DONE]\n\n"
    )
    chat_route = respx.post(f"{config.PLAYGROUND_LLAMA_URL}/v1/chat/completions").mock(
        return_value=httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content=sse_payload.encode(),
        )
    )

    assert client.post(f"/api/runs/{run.id}/playground/start", json={"mode": "cpu"}).status_code == 200

    with client.stream(
        "POST",
        f"/api/runs/{run.id}/playground/chat",
        json={"messages": [{"role": "user", "content": "Say hi"}]},
    ) as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        events = [
            json.loads(line[len("data: ") :])
            for line in resp.iter_lines()
            if line.startswith("data: ")
        ]

    assert chat_route.call_count == 1
    deltas = [e["delta"] for e in events if "delta" in e]
    assert "".join(deltas) == "Hello world!"
    assert events[-1].get("done") is True


# --- 5. GPU session: pricing, budget refusal, lifecycle, teardown, orphan sweep -------------------


def test_gpu_playground_budget_refusal_and_lifecycle(app, client, db, data_dir):
    from tuneflow_api.models import PlaygroundSession, User
    from tuneflow_api.playground.service import playground_watchdog

    setup_admin(client)
    connect_vast(client)
    m_id = add_member(client, "lowbudget@example.com", budget=0.52)
    vast = FakeVast(offers=[make_offer(10, "RTX 4090", 24, 0.40)])  # 15 min = $0.10
    _set_vast(app, vast)

    member = db.get(User, m_id)
    run = _ready_run(db, member, data_dir, run_id="run_gpu_1", model_id="qwen-2.5-7b")
    # run already spent $0.50, so member has $0.02 left < $0.10 needed for 15 min GPU.

    login(client, "lowbudget@example.com")
    st = client.get(f"/api/runs/{run.id}/playground").json()
    assert st["gpu"]["available"] is True
    assert st["gpu"]["price_usd"] == pytest.approx(0.10, abs=0.02)
    assert st["gpu"]["over_budget"] is True

    refused = client.post(f"/api/runs/{run.id}/playground/start", json={"mode": "gpu"})
    assert refused.status_code == 400
    assert "budget" in refused.json()["detail"].lower()
    assert vast.live_ids == []

    # Raise budget so GPU start succeeds.
    member.monthly_budget_usd = 5.00
    db.commit()

    started = client.post(f"/api/runs/{run.id}/playground/start", json={"mode": "gpu"})
    assert started.status_code == 200, started.text
    s_body = started.json()["session"]
    assert s_body["mode"] == "gpu"
    assert s_body["status"] == "starting"
    assert s_body["max_cost_usd"] > 0
    assert len(vast.created) == 1
    iid = vast.created[0]["id"]
    # Label carries install id + pg_ prefix so orphan sweep recognizes it.
    inst_id = install_id_for(app.state.keys.hmac_key)
    assert vast.created[0]["label"].startswith(f"tuneflow-{inst_id}-pg_")
    # Backend host/token never leaked.
    raw = json.dumps(started.json())
    assert "10.0.0." not in raw
    assert "backend_token" not in raw

    # Active GPU session holds its max cost against available budget.
    assert budget.available_budget_usd(db, member) < 4.50

    # Vast instance becomes running with public IP & port -> status becomes ready, host still hidden.
    vast.set_endpoint(iid, "203.0.113.42", 18000)
    vast.set_state(iid, "running")
    st2 = client.get(f"/api/runs/{run.id}/playground").json()
    assert st2["session"]["status"] == "ready"
    assert st2["session"]["seconds_left"] > 0
    assert "203.0.113.42" not in json.dumps(st2)
    assert "18000" not in json.dumps(st2)

    # Stop tears down Vast instance and records final spend in monthly budget.
    stopped = client.post(f"/api/runs/{run.id}/playground/stop")
    assert stopped.status_code == 200
    assert stopped.json()["session"] is None
    assert iid in vast.destroyed
    assert vast.live_ids == []

    # Watchdog tears down GPU sessions that exceed 15 minutes.
    started2 = client.post(f"/api/runs/{run.id}/playground/start", json={"mode": "gpu"})
    assert started2.status_code == 200
    iid2 = vast.created[1]["id"]
    pg2 = db.query(PlaygroundSession).filter(PlaygroundSession.vast_instance_id == iid2).one()
    pg2.status = "ready"
    pg2.started_at = datetime.now(UTC) - timedelta(minutes=16)
    pg2.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()

    import asyncio

    asyncio.run(playground_watchdog(db, vast))
    db.refresh(pg2)
    assert pg2.status == "stopped"
    assert iid2 in vast.destroyed
    assert pg2.spent_usd > 0
    assert budget.playground_spent_this_month(db, member.id) > 0


def test_gpu_teardown_on_start_failure_and_orphan_sweep(app, client, db, data_dir, monkeypatch):
    from tuneflow_api.models import PlaygroundSession, User

    setup_admin(client)
    connect_vast(client)
    vast = FakeVast(offers=[make_offer(10, "RTX 4090", 24, 0.40)])
    _set_vast(app, vast)

    admin = db.query(User).filter(User.role == "admin").one()
    run = _ready_run(db, admin, data_dir, run_id="run_gpu_fail", model_id="qwen-2.5-7b")

    # Simulate DB commit failing right after Vast rented the machine -> finally MUST destroy it!
    real_commit = db.commit
    calls = {"n": 0}

    def boom_on_second():
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("db hiccup after rent")
        return real_commit()

    monkeypatch.setattr(db, "commit", boom_on_second)
    # Use service directly to verify guaranteed teardown on post-rent exception.
    import asyncio

    from tuneflow_api.playground.service import start_gpu_session

    with pytest.raises(RuntimeError, match="db hiccup"):
        asyncio.run(
            start_gpu_session(
                db,
                vast,
                run,
                admin,
                install_id=install_id_for(app.state.keys.hmac_key),
                fernet=app.state.keys.fernet,
                image="tuneflow/runner:latest",
                hf_token=None,
            )
        )
    assert len(vast.created) == 1
    assert vast.created[0]["id"] in vast.destroyed
    assert vast.live_ids == []

    # Restore commit and test orphan sweep for playground instances.
    monkeypatch.setattr(db, "commit", real_commit)
    inst_id = install_id_for(app.state.keys.hmac_key)
    stray_pg = vast.add_stray(f"tuneflow-{inst_id}-pg_deadbeef", dph_usd=0.40)
    other_install_pg = vast.add_stray("tuneflow-otherinstall-pg_12345678", dph_usd=0.40)

    # Active playground session must NOT be destroyed by orphan sweep.
    active_iid = vast.add_stray(f"tuneflow-{inst_id}-pg_live1234", dph_usd=0.40)
    db.add(
        PlaygroundSession(
            id="pg_live1234",
            run_id=run.id,
            user_id=admin.id,
            mode="gpu",
            status="ready",
            vast_instance_id=active_iid,
            label=f"tuneflow-{inst_id}-pg_live1234",
            dph_usd=0.40,
            max_cost_usd=0.10,
            spent_usd=0.01,
            started_at=datetime.now(UTC),
            expires_at=datetime.now(UTC) + timedelta(minutes=14),
            last_activity_at=datetime.now(UTC),
        )
    )
    db.commit()

    asyncio.run(lifecycle.orphan_sweep(db, vast, install_id=inst_id))
    assert stray_pg in vast.destroyed
    assert active_iid not in vast.destroyed
    assert other_install_pg not in vast.destroyed


# --- 6. Authz: visibility & owner-only GPU start --------------------------------------------------


def test_playground_authz_visibility_and_owner_only_gpu(app, client, db, data_dir):
    from tuneflow_api.models import User

    setup_admin(client)
    connect_vast(client)
    owner_id = add_member(client, "owner@example.com", budget=20.0)
    add_member(client, "other@example.com", budget=20.0)
    vast = FakeVast(offers=[make_offer(10, "RTX 4090", 24, 0.40)])
    _set_vast(app, vast)

    owner = db.get(User, owner_id)
    run = _ready_run(db, owner, data_dir, run_id="run_authz", model_id="llama-3.2-3b")

    # Other member cannot see the run's playground.
    login(client, "other@example.com")
    assert client.get(f"/api/runs/{run.id}/playground").status_code == 404
    assert client.post(f"/api/runs/{run.id}/playground/start", json={"mode": "cpu"}).status_code == 404
    assert client.post(f"/api/runs/{run.id}/playground/stop").status_code == 404

    # Admin can see the run's playground, but starting GPU is owner-only (403).
    login_admin(client)
    st = client.get(f"/api/runs/{run.id}/playground")
    assert st.status_code == 200
    assert st.json()["gpu"]["can_start"] is False

    r_gpu = client.post(f"/api/runs/{run.id}/playground/start", json={"mode": "gpu"})
    assert r_gpu.status_code == 403
    assert vast.live_ids == []

    # Owner CAN start GPU.
    login(client, "owner@example.com")
    st_owner = client.get(f"/api/runs/{run.id}/playground").json()
    assert st_owner["gpu"]["can_start"] is True
    r_ok = client.post(f"/api/runs/{run.id}/playground/start", json={"mode": "gpu"})
    assert r_ok.status_code == 200


# --- 7. Security fixes (S1 SSRF & S2 session ownership) -------------------------------------------


@respx.mock
def test_gguf_ssrf_blocks_metadata_uri_and_private_redirect(tmp_path, db, data_dir):
    from tuneflow_api.models import User
    from tuneflow_api.playground.cache import ensure_cached_gguf, find_gguf_url

    user = User(email="ssrf@example.com", name="SSRF", password_hash="x", role="member", monthly_budget_usd=20.0)
    db.add(user)
    db.commit()
    run = _ready_run(db, user, data_dir, run_id="run_ssrf", gguf_uri="http://169.254.169.254/latest/meta-data/")
    arts = db.query(Artifact).filter(Artifact.run_id == run.id).all()

    # 1. Hostile metadata URI must never be returned by find_gguf_url.
    assert find_gguf_url(run, arts) is None

    # 2. Direct call to ensure_cached_gguf with metadata URI is refused with a plain message.
    meta_route = respx.get("http://169.254.169.254/x").mock(return_value=httpx.Response(200, content=b"secret"))
    with pytest.raises(ValueError) as exc1:
        ensure_cached_gguf(tmp_path / "cache1", "run_ssrf", "http://169.254.169.254/x")
    assert not meta_route.called
    assert "not allowed" in str(exc1.value).lower() or "https" in str(exc1.value).lower()

    # 3. Redirect from an allowed host to a private IP (literal or DNS-resolved) is refused with a plain message.
    respx.get(f"https://{PUBLIC_HF_IP}/alice/a/resolve/main/a.gguf").mock(
        return_value=httpx.Response(302, headers={"Location": "https://127.0.0.1/secret"})
    )
    priv_route = respx.get("https://127.0.0.1/secret").mock(return_value=httpx.Response(200, content=b"secret"))
    with pytest.raises(ValueError) as exc2:
        ensure_cached_gguf(tmp_path / "cache2", "run_redir", "https://huggingface.co/alice/a/resolve/main/a.gguf")
    assert not priv_route.called
    assert "private" in str(exc2.value).lower() or "allowed" in str(exc2.value).lower()

    respx.get(f"https://{PUBLIC_HF_IP}/alice/b/resolve/main/b.gguf").mock(
        return_value=httpx.Response(302, headers={"Location": "https://private.hf.co/secret.gguf"})
    )
    with pytest.raises(ValueError) as exc3:
        ensure_cached_gguf(tmp_path / "cache3", "run_redir2", "https://huggingface.co/alice/b/resolve/main/b.gguf")
    assert "private" in str(exc3.value).lower()


@respx.mock
def test_admin_cannot_chat_or_stop_members_playground_session(app, client, db, data_dir):
    from tuneflow_api.models import PlaygroundSession, User

    setup_admin(client)
    connect_vast(client)
    owner_id = add_member(client, "member_owner@example.com", budget=20.0)
    vast = FakeVast(offers=[make_offer(11, "RTX 4090", 24, 0.40)])
    _set_vast(app, vast)

    owner = db.get(User, owner_id)
    run = _ready_run(db, owner, data_dir, run_id="run_s2", model_id="llama-3.2-3b")

    # Owner starts a paid GPU session and it becomes ready.
    login(client, "member_owner@example.com")
    r_start = client.post(f"/api/runs/{run.id}/playground/start", json={"mode": "gpu"})
    assert r_start.status_code == 200, r_start.text
    pg = db.query(PlaygroundSession).filter(PlaygroundSession.run_id == run.id).one()
    pg.status = "ready"
    pg.backend_url = "http://203.0.113.50:8000"
    db.commit()

    proxy_route = respx.post("http://203.0.113.50:8000/v1/chat/completions").mock(
        return_value=httpx.Response(200, content=b'data: {"choices":[{"delta":{"content":"hi"}}]}\n\ndata: [DONE]\n\n')
    )

    # Admin can see the run, but must get 404 when trying to chat on or stop the owner's session.
    login_admin(client)
    r_chat = client.post(
        f"/api/runs/{run.id}/playground/chat",
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert r_chat.status_code == 404
    assert not proxy_route.called

    r_stop = client.post(f"/api/runs/{run.id}/playground/stop")
    assert r_stop.status_code == 404
    db.refresh(pg)
    assert pg.status == "ready"
