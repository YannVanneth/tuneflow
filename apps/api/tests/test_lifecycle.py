"""Worker-side run lifecycle against FakeVast: renting, teardown, watchdog, spend cap and orphan sweep."""

import asyncio
import base64
import json
from datetime import UTC, datetime, timedelta

import pytest

from tests.fakes.vast import FakeVast, make_offer
from tests.helpers_runs import make_booted_run, make_dataset, make_run, make_user
from tuneflow_api.core.instance_key import install_id
from tuneflow_api.estimator.catalog import get_model
from tuneflow_api.jobspec import JobSpec
from tuneflow_api.models import Instance, Run
from tuneflow_api.providers.vast.types import VastError
from tuneflow_api.runs import lifecycle
from tuneflow_api.runs.jobspec_compiler import compile_jobspec
from tuneflow_api.runs.tokens import check_run_token, run_token

HMAC = "test-hmac-key"
INSTALL = install_id(HMAC)


@pytest.fixture()
def env(app, data_dir):
    from fastapi.testclient import TestClient

    with TestClient(app):
        db = app.state.session_factory()
        user = make_user(db)
        ds = make_dataset(db, user, data_dir)
        yield db, user, ds
        db.close()


def start(db, vast, run_id="run_test", **kw):
    opts = {"public_url": "https://tf.example.com", "image": "ghcr.io/tuneflow/runner:test", "hmac_key": HMAC,
            "team_cap_usd": 5.0}
    opts.update(kw)
    asyncio.run(lifecycle.start_run(db, vast, run_id, **opts))
    db.expire_all()
    return db.get(Run, run_id)


def instances(db, run_id="run_test"):
    db.expire_all()
    return db.query(Instance).filter_by(run_id=run_id).all()


# --- tokens and JobSpec ----------------------------------------------------------------------------


def test_run_token_is_hmac_of_purpose_and_run_id():
    t = run_token(HMAC, "run_a", "events")
    assert len(t) == 64 and t != run_token(HMAC, "run_b", "events") and t != run_token("other", "run_a", "events")
    assert t != run_token(HMAC, "run_a", "data")
    assert check_run_token(HMAC, "run_a", t, "events")
    assert not check_run_token(HMAC, "run_a", t, "data")
    assert not check_run_token(HMAC, "run_a", t[:-1] + "0" if t[-1] != "0" else t[:-1] + "1", "events")
    assert not check_run_token(HMAC, "run_a", "", "events")


def test_jobspec_compiles_and_validates(env):
    db, user, ds = env
    run = make_run(db, user, ds, hf_repo="team/support-bot")
    model = get_model(run.model_id)
    from tuneflow_api.estimator import training_plan

    plan = training_plan(model, ds.n_examples, ds.n_tokens, "standard")
    spec = compile_jobspec(run=run, dataset=ds, model=model, plan=plan, public_url="https://tf.example.com/",
                           token=run_token(HMAC, run.id, "data"), hf_token_env="TF_HF_TOKEN")
    assert isinstance(spec, JobSpec)
    again = JobSpec.model_validate_json(spec.model_dump_json())
    assert again.run_id == run.id
    assert again.model.base == model.hf_id
    assert again.data.format == "chat"
    assert again.data.url.startswith(f"https://tf.example.com/api/runner/runs/{run.id}/data?token=")
    assert again.callback.url == f"https://tf.example.com/api/runner/runs/{run.id}/events"
    assert again.callback.token_env == "TF_CALLBACK_TOKEN"
    assert again.method.objective == "sft" and again.train.epochs == plan.epochs
    assert [o.root.type for o in again.outputs] == ["hf_hub"]
    assert again.outputs[0].root.repo_id == "team/support-bot"


# --- renting ---------------------------------------------------------------------------------------


def test_start_run_rents_cheapest_fit_and_boots(env):
    db, user, ds = env
    make_run(db, user, ds, hf_repo="team/bot")
    vast = FakeVast(offers=[make_offer(1, "RTX 3060", 12, 0.10, disk_gb=40), make_offer(2, "RTX 4090", 24, 0.40),
                            make_offer(3, "A100", 80, 1.50)])
    run = start(db, vast, hf_token="hf_secret")
    assert run.status == "booting"
    assert run.dph_usd == 0.40 and run.gpu_name == "RTX 4090"
    assert run.started_at is not None and run.estimate_json
    [created] = vast.created
    assert created["label"] == f"tuneflow-{INSTALL}-run_test"
    env_vars = created["env"]
    assert env_vars["TF_CALLBACK_TOKEN"] == run_token(HMAC, "run_test", "events")
    assert env_vars["TF_HF_TOKEN"] == "hf_secret"
    spec = JobSpec.model_validate_json(base64.b64decode(env_vars["TF_JOBSPEC_B64"]))
    assert spec.run_id == "run_test"
    assert "tuneflow-runner run --spec /job.json" in created["onstart"]
    [inst] = instances(db)
    assert inst.vast_id == created["id"] and inst.status == "running" and inst.dph_usd == 0.40
    assert json.loads(run.jobspec_json)["run_id"] == "run_test"


def test_start_run_is_idempotent(env):
    db, user, ds = env
    make_run(db, user, ds)
    vast = FakeVast(offers=[make_offer(1)])
    start(db, vast)
    start(db, vast)  # a retried job must not rent a second GPU
    assert len(vast.created) == 1


def test_offer_gone_tries_next_then_fails_cleanly(env):
    db, user, ds = env
    make_run(db, user, ds)
    vast = FakeVast(offers=[make_offer(i, dph_usd=0.30 + i / 100) for i in range(1, 6)])
    for _ in range(3):
        vast.fail_next("create_instance", VastError("offer_gone", "no such ask"))
    run = start(db, vast)
    assert vast.calls.count("create_instance") == 3  # at most 3 offers tried
    assert run.status == "failed" and run.failure_code == "no_gpu_available"
    assert run.finished_at is not None
    assert vast.live_ids == [] and instances(db) == []


def test_offer_gone_then_next_offer_works(env):
    db, user, ds = env
    make_run(db, user, ds)
    vast = FakeVast(offers=[make_offer(1, dph_usd=0.3), make_offer(2, dph_usd=0.4)])
    vast.fail_next("create_instance", VastError("offer_gone"))
    run = start(db, vast)
    assert run.status == "booting" and run.dph_usd == 0.4


def test_create_error_with_no_machine_behind_it_fails_cleanly(env):
    """An unclear create error, and Vast has no machine under the run's label: the run fails, nothing left.
    (When Vast does have one, the run adopts it: test_m3_fixes.)"""
    db, user, ds = env
    make_run(db, user, ds)
    vast = FakeVast(offers=[make_offer(1)])
    vast.fail_next("create_instance", VastError("unknown", "timeout"))
    run = start(db, vast)
    assert run.status == "failed"
    assert vast.live_ids == []


def test_no_offer_within_cap_fails_without_renting(env):
    db, user, ds = env
    make_run(db, user, ds, cap=0.05)
    vast = FakeVast(offers=[make_offer(1, dph_usd=2.0)])
    run = start(db, vast)
    assert run.status == "failed" and run.failure_code == "no_gpu_available"
    assert vast.created == []


@pytest.mark.parametrize(
    ("vast_code", "run_code"), [("auth", "vast_key_invalid"), ("insufficient_credit", "vast_low_credit")]
)
def test_vast_account_problems_fail_plainly(env, vast_code, run_code):
    db, user, ds = env
    make_run(db, user, ds)
    vast = FakeVast(offers=[make_offer(1)])
    vast.fail_next("create_instance", VastError(vast_code))
    run = start(db, vast)
    assert run.failure_code == run_code
    assert vast.live_ids == []


def test_start_run_rechecks_limits(env):
    db, user, ds = env
    make_run(db, user, ds, cap=8.0)
    vast = FakeVast(offers=[make_offer(1)])
    run = start(db, vast, team_cap_usd=5.0)
    assert run.failure_code == "over_run_cap" and vast.created == []

    user.monthly_budget_usd = 1.0
    db.commit()
    make_run(db, user, ds, run_id="run_two", cap=2.0)
    run = start(db, vast, run_id="run_two")
    assert run.failure_code == "over_monthly_budget" and vast.created == []


def test_cancel_requested_while_provisioning_destroys_new_machine(env):
    db, user, ds = env
    make_run(db, user, ds, cancel_requested=True)
    vast = FakeVast(offers=[make_offer(1)])
    run = start(db, vast)
    assert run.status == "cancelled" and vast.live_ids == []


# --- cancel and finish -----------------------------------------------------------------------------


def test_cancel_destroys_instance(env):
    db, user, ds = env
    vast = FakeVast()
    run, iid = make_booted_run(db, user, ds, vast, started_at=datetime.now(UTC) - timedelta(minutes=30))
    run.cancel_requested = True
    db.commit()
    asyncio.run(lifecycle.cancel_run(db, vast, run.id))
    db.expire_all()
    run = db.get(Run, run.id)
    assert run.status == "cancelled" and run.finished_at is not None
    assert iid in vast.destroyed and vast.live_ids == []
    assert instances(db)[0].status == "destroyed"
    assert run.spent_usd == pytest.approx(0.2, abs=0.01)  # 30 minutes at $0.40/h


def test_destroy_failure_is_retried_by_the_sweep(env):
    db, user, ds = env
    vast = FakeVast()
    run, _ = make_booted_run(db, user, ds, vast)
    run.cancel_requested = True
    db.commit()
    vast.fail_next("destroy_instance", VastError("unavailable"))
    asyncio.run(lifecycle.cancel_run(db, vast, run.id))
    assert instances(db)[0].status == "destroy_failed"
    assert db.get(Run, run.id).status == "cancelled"
    asyncio.run(lifecycle.orphan_sweep(db, vast, install_id=INSTALL))
    assert instances(db)[0].status == "destroyed"
    assert vast.live_ids == []


# --- watchdog --------------------------------------------------------------------------------------


def test_watchdog_destroys_silent_machine(env):
    db, user, ds = env
    vast = FakeVast()
    now = datetime.now(UTC)
    # Training, last heard from 11 minutes ago -> heartbeat_timeout.
    _, silent_iid = make_booted_run(db, user, ds, vast, run_id="run_silent", started_at=now - timedelta(hours=1),
                                         last_heartbeat_at=now - timedelta(minutes=11))
    # Booting for 26 minutes without a word -> boot_timeout.
    _, slow_iid = make_booted_run(db, user, ds, vast, run_id="run_slow", status="booting",
                                     started_at=now - timedelta(minutes=26))
    # Booting for 20 minutes is still fine.
    _, ok_iid = make_booted_run(db, user, ds, vast, run_id="run_ok", status="booting",
                                 started_at=now - timedelta(minutes=20))
    # Vast says the machine exited -> gpu_lost.
    _, dead_iid = make_booted_run(db, user, ds, vast, run_id="run_dead", started_at=now - timedelta(minutes=5))
    vast.set_state(dead_iid, "exited")

    asyncio.run(lifecycle.watchdog(db, vast, now=now))
    db.expire_all()
    assert db.get(Run, "run_silent").failure_code == "heartbeat_timeout"
    assert db.get(Run, "run_slow").failure_code == "boot_timeout"
    assert db.get(Run, "run_dead").failure_code == "gpu_lost"
    assert db.get(Run, "run_ok").status == "booting"
    for rid in ("run_silent", "run_slow", "run_dead"):
        r = db.get(Run, rid)
        assert r.status == "failed" and r.finished_at is not None
    assert vast.live_ids == [ok_iid]
    assert {silent_iid, slow_iid, dead_iid} <= set(vast.destroyed)


def test_watchdog_fails_stuck_provisioning(env):
    db, user, ds = env
    vast = FakeVast()
    now = datetime.now(UTC)
    make_run(db, user, ds, status="provisioning", last_heartbeat_at=now - timedelta(minutes=11))
    asyncio.run(lifecycle.watchdog(db, vast, now=now))
    db.expire_all()
    assert db.get(Run, "run_test").status == "failed"


def test_spend_cap_stops_run(env):
    db, user, ds = env
    vast = FakeVast()
    now = datetime.now(UTC)
    # $1.20/h for 1 h 5 min against a $1.00 cap; the machine keeps sending heartbeats.
    run, iid = make_booted_run(db, user, ds, vast, dph=1.2, cap=1.0, started_at=now - timedelta(minutes=65),
                               last_heartbeat_at=now)
    asyncio.run(lifecycle.watchdog(db, vast, now=now))
    db.expire_all()
    run = db.get(Run, run.id)
    assert run.status == "failed" and run.failure_code == "over_run_cap"
    assert iid in vast.destroyed and vast.live_ids == []
    assert run.spent_usd <= 1.0 + 1.2 / 60 + 1e-9  # never more than cap + one minute of price


def test_watchdog_updates_spend_every_tick(env):
    db, user, ds = env
    vast = FakeVast()
    now = datetime.now(UTC)
    run, _ = make_booted_run(db, user, ds, vast, dph=0.6, started_at=now - timedelta(minutes=30), last_heartbeat_at=now)
    asyncio.run(lifecycle.watchdog(db, vast, now=now))
    db.expire_all()
    assert db.get(Run, run.id).spent_usd == pytest.approx(0.3, abs=0.001)
    assert db.get(Run, run.id).status == "training"


def test_watchdog_tears_down_finished_runs_still_holding_a_machine(env):
    """The runner said "succeeded" but the teardown job never ran (e.g. Redis was down)."""
    db, user, ds = env
    vast = FakeVast()
    run, _ = make_booted_run(db, user, ds, vast, status="ready")
    run.finished_at = datetime.now(UTC)
    db.commit()
    asyncio.run(lifecycle.watchdog(db, vast))
    assert vast.live_ids == [] and instances(db)[0].status == "destroyed"


# --- orphan sweep ----------------------------------------------------------------------------------


def test_orphan_sweep_destroys_unowned_instances(env):
    db, user, ds = env
    vast = FakeVast()
    now = datetime.now(UTC)
    _, live_iid = make_booted_run(db, user, ds, vast, run_id="run_live")
    # The worker crashed after renting: the run is long finished but its machine still runs.
    done, done_iid = make_booted_run(db, user, ds, vast, run_id="run_done", status="failed")
    done.finished_at = now
    db.commit()
    stray = vast.add_stray(f"tuneflow-{INSTALL}-run_unknown")  # no run at all
    # An active run whose recorded machine is not the one Vast has under its label.
    _, lost_iid = make_booted_run(db, user, ds, vast, run_id="run_lost")
    vast.instances.pop(lost_iid)
    lost_extra = vast.add_stray("tuneflow-run_lost")
    mine_not = vast.add_stray("someone-elses-machine")  # not ours: never touched

    asyncio.run(lifecycle.orphan_sweep(db, vast, install_id=INSTALL))
    db.expire_all()
    assert set(vast.live_ids) == {live_iid, mine_not}
    assert {done_iid, stray, lost_extra} <= set(vast.destroyed)
    assert db.get(Run, "run_live").status == "training"
    assert db.get(Run, "run_lost").status == "failed"


def test_orphan_sweep_leaves_machine_being_rented(env):
    db, user, ds = env
    vast = FakeVast()
    make_run(db, user, ds, status="provisioning", last_heartbeat_at=datetime.now(UTC))
    iid = vast.add_stray("tuneflow-run_test")  # start_run is between create and commit
    asyncio.run(lifecycle.orphan_sweep(db, vast, install_id=INSTALL))
    assert vast.live_ids == [iid]
