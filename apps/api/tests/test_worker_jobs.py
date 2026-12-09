"""The arq job functions wire settings + a VastClient into runs/lifecycle.py (FakeVast here)."""

import asyncio

import pytest
from fastapi.testclient import TestClient

from tests.fakes.vast import FakeVast, make_offer
from tests.helpers_runs import make_booted_run, make_dataset, make_run, make_user
from tuneflow_api.core.instance_key import install_id
from tuneflow_api.models import Dataset, Run, User
from tuneflow_api.settings_service import SettingsService


@pytest.fixture()
def ctx(app, data_dir):
    with TestClient(app):
        vast = FakeVast(offers=[make_offer(1)])
        made: list[str] = []

        def factory(api_key: str):
            made.append(api_key)
            return vast

        db = app.state.session_factory()
        user = make_user(db)
        make_dataset(db, user, data_dir)
        db.close()
        yield {"session_factory": app.state.session_factory, "keys": app.state.keys, "vast_factory": factory,
               "vast": vast, "made": made}


def configure(ctx, **groups):
    db = ctx["session_factory"]()
    settings = SettingsService(db, ctx["keys"])
    for group, values in groups.items():
        settings.set_group(group, values)
    db.close()


def run_status(ctx, run_id="run_test"):
    db = ctx["session_factory"]()
    try:
        return db.get(Run, run_id)
    finally:
        db.close()


def seed_run(ctx, **kw):
    db = ctx["session_factory"]()
    user = db.query(User).first()
    ds = db.query(Dataset).first()
    run = make_run(db, user, ds, **kw)
    db.close()
    return run


def test_worker_start_run_uses_settings(ctx):
    from tuneflow_api import worker

    configure(ctx, vast={"api_key": "vk"}, public_url={"mode": "custom", "custom_url": "https://tf.example.com"})
    seed_run(ctx)
    asyncio.run(worker.start_run(ctx, "run_test"))
    assert ctx["made"] == ["vk"]
    assert run_status(ctx).status == "booting"
    [created] = ctx["vast"].created
    assert created["image"] == "ghcr.io/tuneflow/runner:latest"


def test_worker_start_run_without_vast_key_fails_plainly(ctx):
    from tuneflow_api import worker

    seed_run(ctx)
    asyncio.run(worker.start_run(ctx, "run_test"))
    run = run_status(ctx)
    assert run.status == "failed" and run.failure_code == "vast_not_connected"
    assert ctx["vast"].created == []


def test_worker_start_run_without_public_address_fails_plainly(ctx):
    from tuneflow_api import worker

    configure(ctx, vast={"api_key": "vk"}, public_url={"mode": "custom", "custom_url": ""})
    seed_run(ctx)
    asyncio.run(worker.start_run(ctx, "run_test"))
    run = run_status(ctx)
    assert run.status == "failed" and run.failure_code == "download_failed"
    assert ctx["vast"].created == []


def test_worker_start_run_crash_fails_preempted_run(ctx, monkeypatch):
    from tuneflow_api import worker

    configure(ctx, vast={"api_key": "vk"}, public_url={"mode": "custom", "custom_url": "https://tf.example.com"})
    seed_run(ctx, status="preempted")

    def boom(_group):
        raise RuntimeError("boom")

    monkeypatch.setattr(worker, "resolve_public_url", boom)
    asyncio.run(worker.start_run(ctx, "run_test"))
    run = run_status(ctx)
    assert run.status == "failed"
    assert run.failure_code == "unknown"


def test_worker_crons_and_cancel(ctx):
    from tuneflow_api import worker

    configure(ctx, vast={"api_key": "vk"})
    db = ctx["session_factory"]()
    run, iid = make_booted_run(db, db.query(User).first(), db.query(Dataset).first(), ctx["vast"])
    run.cancel_requested = True
    db.commit()
    db.close()
    stray = ctx["vast"].add_stray(f"tuneflow-{install_id(ctx['keys'].hmac_key)}-run_gone")
    asyncio.run(worker.cancel_run(ctx, "run_test"))
    assert run_status(ctx).status == "cancelled"
    asyncio.run(worker.watchdog(ctx))
    asyncio.run(worker.orphan_sweep(ctx))
    asyncio.run(worker.teardown_run(ctx, "run_test"))
    assert ctx["vast"].live_ids == [] and {iid, stray} <= set(ctx["vast"].destroyed)


def test_worker_crons_skip_without_vast_key(ctx):
    from tuneflow_api import worker

    asyncio.run(worker.watchdog(ctx))
    asyncio.run(worker.orphan_sweep(ctx))
    assert ctx["made"] == []


def test_worker_settings_register_jobs_and_crons():
    from tuneflow_api import worker

    names = {getattr(f, "name", None) or f.__name__ for f in worker.WorkerSettings.functions}
    assert {"start_run", "cancel_run", "teardown_run"} <= names
    crons = {c.coroutine.__name__: c for c in worker.WorkerSettings.cron_jobs}
    assert {"watchdog", "orphan_sweep", "heartbeat"} <= set(crons)
    assert crons["orphan_sweep"].minute == set(range(0, 60, 5))
