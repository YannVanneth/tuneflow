"""GPU demo mode (TUNEFLOW_DEMO_GPU=1): the whole flow with no Vast.ai account and nothing rented or charged."""

import asyncio
import importlib
import itertools
import time

import pytest
from fastapi.testclient import TestClient

from tests.helpers_runs import chat_line, setup_admin, upload
from tuneflow_api.core import config
from tuneflow_api.events import RunnerEvent
from tuneflow_api.models import Instance, Run
from tuneflow_api.providers.vast.demo import DEMO_OFFERS, DemoVast
from tuneflow_api.providers.vast.types import OfferQuery
from tuneflow_api.runs import demo


@pytest.fixture()
def demo_on(monkeypatch):
    monkeypatch.setattr(config, "DEMO_GPU", True)
    monkeypatch.setattr(config, "DEMO_GPU_SECONDS", 2.0)
    monkeypatch.setattr(demo, "WATCH_SECONDS", 0.2)


def wait_for(fn, timeout=15.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = fn()
        if value:
            return value
        time.sleep(0.05)
    raise AssertionError("timed out")


def start_demo_run(client, **kw):
    setup_admin(client)  # note: no Vast.ai key is ever saved
    ds = upload(client, "\n".join(chat_line(f"q{i}", f"a{i}") for i in range(20)) + "\n").json()["id"]
    body = {"name": "Demo bot", "dataset_id": ds, "model_id": "llama-3.2-3b", "effort": "quick", "max_spend_usd": 2.0}
    body.update(kw)
    r = client.post("/api/runs", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


# --- the flag --------------------------------------------------------------------------------------


def test_demo_mode_is_off_by_default(monkeypatch):
    monkeypatch.delenv("TUNEFLOW_DEMO_GPU", raising=False)
    try:
        assert importlib.reload(config).DEMO_GPU is False
        monkeypatch.setenv("TUNEFLOW_DEMO_GPU", "yes")  # only "1" turns it on
        assert importlib.reload(config).DEMO_GPU is False
        monkeypatch.setenv("TUNEFLOW_DEMO_GPU", "1")
        assert importlib.reload(config).DEMO_GPU is True
    finally:
        monkeypatch.delenv("TUNEFLOW_DEMO_GPU", raising=False)
        importlib.reload(config)


def test_flag_off_uses_the_real_vast_factory(client):
    from tuneflow_api.providers.vast.client import VastHttpClient
    from tuneflow_api.routers import estimates

    assert config.DEMO_GPU is False
    setup_admin(client)
    assert client.get("/api/runs/limits").json()["demo_gpu"] is False
    # Not connected: no client at all, and starting a run asks for Vast.ai.
    db = client.app.state.session_factory()
    from tuneflow_api.settings_service import SettingsService

    settings = SettingsService(db, client.app.state.keys)
    assert estimates.vast_for(client.app, settings) is None
    settings.set_group("vast", {"api_key": "vk"})
    assert isinstance(estimates.vast_for(client.app, settings), VastHttpClient)
    db.close()
    assert not hasattr(client.app.state, "demo")


def test_worker_uses_demo_vast_only_in_demo_mode(app, monkeypatch):
    from tuneflow_api import worker

    async def vast_of(ctx):
        from tuneflow_api.settings_service import SettingsService

        db = app.state.session_factory()
        try:
            async with worker._vast(ctx, SettingsService(db, app.state.keys)) as v:
                return v
        finally:
            db.close()

    with TestClient(app):
        ctx = {"vast_factory": lambda key: pytest.fail("the real factory must not be used")}
        monkeypatch.setattr(config, "DEMO_GPU", True)
        assert isinstance(asyncio.run(vast_of(ctx)), DemoVast)
        monkeypatch.setattr(config, "DEMO_GPU", False)
        assert asyncio.run(vast_of(ctx)) is None  # no key saved: Vast.ai is not connected


# --- DemoVast --------------------------------------------------------------------------------------


def test_demo_vast_offers_realistic_gpus_and_never_rents():
    names = {o.gpu_name: (o.dph_usd, o.gpu_ram_gb) for o in DEMO_OFFERS}
    assert names["RTX 3090"] == (0.22, 24) and names["RTX 4090"] == (0.40, 24)
    assert names["RTX A6000"] == (0.55, 48) and names["A100 SXM4"] == (1.30, 80)

    async def go():
        vast = DemoVast()
        big = await vast.search_offers(OfferQuery(min_gpu_ram_gb=40, max_dph_usd=5))
        assert {o.gpu_name for o in big} == {"RTX A6000", "A100 SXM4"}
        assert await vast.search_offers(OfferQuery(min_gpu_ram_gb=24, max_dph_usd=0.3)) == [
            o for o in DEMO_OFFERS if o.gpu_name == "RTX 3090"]
        iid = await vast.create_instance(DEMO_OFFERS[0].id, image="i", env={}, disk_gb=60, label="tuneflow-r",
                                         onstart="x")
        assert (await vast.show_instance(iid)).state == "running"
        assert [i.id for i in await vast.list_instances()] == [iid]
        await vast.destroy_instance(iid)
        await vast.destroy_instance(iid)  # idempotent
        assert await vast.show_instance(iid) is None and await vast.list_instances() == []
        # A demo machine started by another process (the API) never looks dead to this one's watchdog.
        assert (await vast.show_instance(424242)).state == "running"
        assert await vast.balance_usd() > 0

    asyncio.run(go())


# --- the simulated runner --------------------------------------------------------------------------


def test_demo_script_is_valid_runner_events_in_order():
    spec = {"run_id": "run_x", "model": {"base": "unsloth/Llama-3.2-3B-Instruct"}, "outputs": []}
    script = demo.demo_script("run_x", spec, seconds=180)
    offsets = [at for at, _ in script]
    assert offsets == sorted(offsets) and offsets[-1] <= 180
    events = [{"run_id": "run_x", "seq": i, "ts": "2026-12-10T08:00:00+00:00", **e} for i, (_, e) in enumerate(script)]
    for e in events:
        RunnerEvent.model_validate(e)
    statuses = [e["status"] for e in events if e["kind"] == "status"]
    assert statuses == ["starting", "prepare_data", "load_and_train", "evaluate", "compare", "merge", "export_gguf",
                        "upload", "succeeded"]
    metrics = [e for e in events if e["kind"] == "metric" and "loss" in e["values"]]
    assert len(metrics) >= 40
    assert metrics[-1]["values"]["loss"] < metrics[0]["values"]["loss"]
    assert metrics[-1]["values"]["progress"] == 1.0 and all(m["values"]["tokens_per_sec"] > 0 for m in metrics)
    assert any("eval_loss" in e["values"] for e in events if e["kind"] == "metric")
    assert sum(e["kind"] == "log" for e in events) >= 3
    beats = [at for at, e in script if e["kind"] == "heartbeat"]
    assert len(beats) == 6 and all(b2 - b1 == 30 for b1, b2 in itertools.pairwise(beats))
    gguf = next(e for e in events if e["kind"] == "artifact" and e["artifact_kind"] == "gguf")
    assert 1.5e9 < gguf["size_bytes"] < 3e9  # a 3B model at q4_k_m is about 2 GB
    upload_art = [e for e in events if e["kind"] == "artifact" and e["uri"].startswith("https://")]
    assert upload_art


# --- end to end inside the API ---------------------------------------------------------------------


def test_demo_run_reaches_ready_with_artifacts_and_destroys(app, demo_on):
    with TestClient(app) as client:
        assert client.get("/api/runs/limits").status_code == 401
        rid = start_demo_run(client)
        assert client.get("/api/runs/limits").json()["demo_gpu"] is True
        detail = wait_for(lambda: (d := client.get(f"/api/runs/{rid}").json())["status"] == "ready" and d)
        assert detail["gpu_name"] == "RTX 3090" and detail["dph_usd"] == 0.22
        assert detail["estimate"]["gpu_name"] == "RTX 3090"
        kinds = {a["kind"] for a in detail["artifacts"]}
        assert "gguf" in kinds and any(a["uri"].startswith("https://") for a in detail["artifacts"])
        assert len(detail["metrics"]) >= 40
        events = client.get(f"/api/runs/{rid}/events").json()
        assert any(e["kind"] == "log" for e in events)

        demo_gpu = app.state.demo
        wait_for(lambda: demo_gpu.vast.live_ids == [])
        db = app.state.session_factory()
        assert {i.status for i in db.query(Instance).filter_by(run_id=rid)} == {"destroyed"}
        db.close()


def test_demo_estimate_needs_no_vast_key(app, demo_on):
    with TestClient(app) as client:
        setup_admin(client)
        ds = upload(client, chat_line() + "\n").json()["id"]
        r = client.post("/api/runs/estimate", json={"dataset_id": ds, "model_id": "qwen-2.5-7b"})
        assert r.status_code == 200, r.text
        assert r.json()["gpu_name"] in {o.gpu_name for o in DEMO_OFFERS}


def test_demo_cancel_stops_the_simulation(app, demo_on, monkeypatch):
    monkeypatch.setattr(config, "DEMO_GPU_SECONDS", 60.0)
    with TestClient(app) as client:
        rid = start_demo_run(client)
        wait_for(lambda: client.get(f"/api/runs/{rid}").json()["status"] == "training")
        r = client.post(f"/api/runs/{rid}/cancel")
        assert r.status_code == 200
        wait_for(lambda: client.get(f"/api/runs/{rid}").json()["status"] == "cancelled")
        demo_gpu = app.state.demo
        wait_for(lambda: demo_gpu.vast.live_ids == [] and not demo_gpu.vast.simulations)
        seen = len(client.get(f"/api/runs/{rid}/events").json())
        time.sleep(1.0)  # 40 metric events in 60 s would add more than one in this second if it still ran
        assert len(client.get(f"/api/runs/{rid}/events").json()) == seen
        db = app.state.session_factory()
        run = db.get(Run, rid)
        assert run.finished_at is not None and run.spent_usd >= 0
        db.close()


def test_demo_spend_moves_while_running(app, demo_on, monkeypatch):
    monkeypatch.setattr(config, "DEMO_GPU_SECONDS", 60.0)
    with TestClient(app) as client:
        rid = start_demo_run(client)
        wait_for(lambda: client.get(f"/api/runs/{rid}").json()["spent_usd"] > 0)
        client.post(f"/api/runs/{rid}/cancel")
        wait_for(lambda: client.get(f"/api/runs/{rid}").json()["status"] == "cancelled")
