"""Tests for interruptible GPU preemption, automatic resume, cap/budget guards, and cleanup."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from tests.fakes.vast import FakeVast, make_offer
from tuneflow_api.autopilot import AdvancedSettings, Decision
from tuneflow_api.core.instance_key import install_id as install_id_for
from tuneflow_api.models import Dataset, Instance, Run, RunSettings, User
from tuneflow_api.runs import lifecycle
from tuneflow_api.runs.schemas import RunChoices
from tuneflow_api.runs.views import run_detail

HMAC_KEY = "test-hmac-key-for-preemption"
START_KW = {
    "public_url": "https://tf.example",
    "image": "tuneflow/runner:test",
    "hmac_key": HMAC_KEY,
    "team_cap_usd": 10.0,
    "hf_token": "hf_secret",
}


def _seed_run(
    db,
    *,
    allow_interruptible: bool = True,
    cost_cap_usd: float = 5.0,
    monthly_budget_usd: float = 20.0,
    run_id: str = "run_preempt1",
    hf_repo: str = "team/bot",
) -> tuple[User, Dataset, Run]:
    user = User(email=f"{run_id}@x.io", name="Tester", password_hash="x", role="member",
                monthly_budget_usd=monthly_budget_usd)
    db.add(user)
    db.commit()
    ds = Dataset(id=f"ds_{run_id}", user_id=user.id, filename="train.jsonl", path="/tmp/train.jsonl",
                 format="chat", n_examples=200, n_tokens=50_000)
    db.add(ds)
    db.commit()
    run = Run(id=run_id, user_id=user.id, name="Interruptible test", dataset_id=ds.id,
              model_id="llama-3.2-3b", effort="quick", status="queued",
              cost_cap_usd=cost_cap_usd, hf_repo=hf_repo)
    db.add(run)
    choices = RunChoices(
        dataset_id=ds.id, model_id="llama-3.2-3b", effort="quick",
        advanced=AdvancedSettings(allow_interruptible=allow_interruptible),
    )
    decision = Decision(
        model_id="llama-3.2-3b", method="qlora", objective="sft", epochs=1.0,
        max_seq_len=2048, lora_r=16, learning_rate=2e-4, batch_size=2, grad_accum=4,
        explanations=["Test decision"],
    )
    db.add(RunSettings(run_id=run.id, choices_json=choices.model_dump_json(),
                       decision_json=decision.model_dump_json()))
    db.commit()
    return user, ds, run


def test_preempt_resume_and_finish_ready(db):
    async def go():
        _, _, run = _seed_run(db, allow_interruptible=True, run_id="run_ok")
        vast = FakeVast(offers=[
            make_offer(1, "RTX 4090", 24, dph_usd=0.60, interruptible=False),
            make_offer(2, "RTX 4090", 24, dph_usd=0.20, interruptible=True),
        ])
        enqueued: list[tuple[str, str]] = []

        async def enqueue(fn: str, rid: str) -> None:
            enqueued.append((fn, rid))

        # 1. Initial start picks the cheaper interruptible offer and sets checkpoint_target.
        await lifecycle.start_run(db, vast, run.id, **START_KW)
        db.refresh(run)
        assert run.status == "booting"
        assert len(vast.created) == 1
        assert vast.created[0]["offer_id"] == 2
        assert vast.created[0]["bid_price_usd"] == 0.20
        first_id = vast.created[0]["id"]
        spec = json.loads(run.jobspec_json)
        assert spec["train"]["save_every_steps"] == 50
        assert spec["checkpoint_target"] == f"hf://team/bot/checkpoints/{run.id}"

        # Runner starts training on instance 1.
        now = datetime.now(UTC)
        lifecycle.record_events(db, run, [
            {"run_id": run.id, "seq": 1, "ts": now.isoformat(), "kind": "status", "status": "load_and_train"},
        ])
        db.refresh(run)
        assert run.status == "training"

        # 2. Instance 1 is taken back (preempted).
        vast.set_state(first_id, "exited")
        await lifecycle.watchdog(db, vast, now=now + timedelta(minutes=2), enqueue=enqueue)
        db.refresh(run)
        assert run.status == "preempted"
        assert first_id in vast.destroyed
        assert enqueued == [("start_run", run.id)]
        detail = run_detail(db, run, is_admin=False)
        assert detail.preemption_count == 1
        assert detail.max_preemptions == 3

        # 3. Resume provisions a second instance with the exact same JobSpec.
        original_spec_json = run.jobspec_json
        await lifecycle.start_run(db, vast, run.id, **START_KW)
        db.refresh(run)
        assert run.status == "booting"
        assert run.jobspec_json == original_spec_json
        assert len(vast.created) == 2
        second_id = vast.created[1]["id"]
        assert second_id != first_id

        # 4. Resumed runner starts at seq=1 again and finishes cleanly!
        ended = lifecycle.record_events(db, run, [
            {"run_id": run.id, "seq": 1, "ts": (now + timedelta(minutes=3)).isoformat(),
             "kind": "status", "status": "load_and_train"},
            {"run_id": run.id, "seq": 2, "ts": (now + timedelta(minutes=4)).isoformat(),
             "kind": "status", "status": "succeeded"},
        ])
        assert ended is True
        db.refresh(run)
        assert run.status == "ready"
        await lifecycle.finish_run(db, vast, run.id)
        assert vast.live_ids == []
        assert set(vast.destroyed) == {first_id, second_id}

    asyncio.run(go())


def test_preempt_beyond_three_fails_and_destroys(db):
    async def go():
        _, _, run = _seed_run(db, allow_interruptible=True, run_id="run_max3")
        vast = FakeVast(offers=[make_offer(2, "RTX 4090", 24, dph_usd=0.20, interruptible=True)])

        await lifecycle.start_run(db, vast, run.id, **START_KW)
        t = datetime.now(UTC)
        # Preemptions 1, 2, 3 all resume.
        for attempt in range(1, 4):
            t += timedelta(minutes=1)
            iid = vast.created[-1]["id"]
            vast.set_state(iid, "exited")
            await lifecycle.watchdog(db, vast, now=t)
            db.refresh(run)
            assert run.status == "preempted", f"attempt {attempt} should preempt"
            assert iid in vast.destroyed
            await lifecycle.start_run(db, vast, run.id, **START_KW)
            db.refresh(run)
            assert run.status == "booting"

        # 4th preemption (beyond 3) fails cleanly and destroys the instance.
        t += timedelta(minutes=1)
        last_id = vast.created[-1]["id"]
        vast.set_state(last_id, "exited")
        await lifecycle.watchdog(db, vast, now=t)
        db.refresh(run)
        assert run.status == "failed"
        assert run.failure_code == "preempt_limit"
        assert vast.live_ids == []
        assert len(vast.created) == 4
        assert len(vast.destroyed) == 4

    asyncio.run(go())


def test_preempt_over_cap_fails_and_destroys(db):
    async def go():
        # Run cap is $0.50; interruptible offer costs $0.20/hr (worst case ~ $0.15 for quick).
        _, _, run = _seed_run(db, allow_interruptible=True, cost_cap_usd=0.50, run_id="run_cap")
        vast = FakeVast(offers=[make_offer(2, "RTX 4090", 24, dph_usd=0.20, interruptible=True)])

        await lifecycle.start_run(db, vast, run.id, **START_KW)
        first_id = vast.created[0]["id"]
        # Simulate 2.2 hours elapsed -> spent = $0.44, leaving only $0.06 under the $0.50 cap.
        t = lifecycle.aware(run.started_at) + timedelta(hours=2, minutes=12)
        run.last_heartbeat_at = t
        db.commit()
        vast.set_state(first_id, "exited")

        await lifecycle.watchdog(db, vast, now=t)
        db.refresh(run)
        assert run.status == "preempted"
        assert first_id in vast.destroyed

        # Resuming sees spent ($0.44) + new estimate > $0.50 cap -> fails with over_run_cap, rents nothing.
        await lifecycle.start_run(db, vast, run.id, **START_KW)
        db.refresh(run)
        assert run.status == "failed"
        assert run.failure_code == "over_run_cap"
        assert len(vast.created) == 1
        assert vast.live_ids == []

    asyncio.run(go())


def test_orphan_sweep_and_heartbeat_timeout_cover_resumed_instances(db):
    async def go():
        _, _, run = _seed_run(db, allow_interruptible=True, run_id="run_sweep")
        vast = FakeVast(offers=[make_offer(2, "RTX 4090", 24, dph_usd=0.20, interruptible=True)])
        iid_str = install_id_for(HMAC_KEY)

        await lifecycle.start_run(db, vast, run.id, **START_KW)
        first_id = vast.created[0]["id"]
        label = vast.created[0]["label"]

        # Preempt instance 1; suppose it lingers on Vast even after preemption.
        vast.set_state(first_id, "exited")
        await lifecycle.watchdog(db, vast, now=datetime.now(UTC) + timedelta(minutes=1))
        db.refresh(run)
        assert run.status == "preempted"

        # Put a stray instance with the same label while run is preempted: sweep destroys it, run stays preempted!
        stray_id = vast.add_stray(label)
        await lifecycle.orphan_sweep(db, vast, install_id=iid_str)
        assert stray_id in vast.destroyed
        db.refresh(run)
        assert run.status == "preempted"

        # Resume -> instance 2.
        await lifecycle.start_run(db, vast, run.id, **START_KW)
        second_id = vast.created[1]["id"]
        db.refresh(run)
        assert run.status == "booting"

        # Orphan sweep keeps active resumed instance 2, destroys any stray under same label.
        stray2 = vast.add_stray(label)
        await lifecycle.orphan_sweep(db, vast, install_id=iid_str)
        assert stray2 in vast.destroyed
        assert second_id in vast.live_ids

        # Heartbeat/boot timeout on resumed instance 2 fails run and destroys instance 2.
        late = lifecycle.aware(run.last_heartbeat_at) + lifecycle.BOOT_TIMEOUT + timedelta(minutes=1)
        await lifecycle.watchdog(db, vast, now=late)
        db.refresh(run)
        assert run.status == "failed"
        assert run.failure_code == "boot_timeout"
        assert vast.live_ids == []
        rows = db.scalars(select(Instance).where(Instance.run_id == run.id)).all()
        assert all(r.status == "destroyed" for r in rows)

    asyncio.run(go())


def test_ondemand_instance_lost_still_fails_as_gpu_lost(db):
    async def go():
        _, _, run = _seed_run(db, allow_interruptible=False, run_id="run_od")
        vast = FakeVast(offers=[make_offer(1, "RTX 4090", 24, dph_usd=0.40, interruptible=False)])

        await lifecycle.start_run(db, vast, run.id, **START_KW)
        iid = vast.created[0]["id"]
        vast.set_state(iid, "exited")
        await lifecycle.watchdog(db, vast, now=datetime.now(UTC) + timedelta(minutes=1))
        db.refresh(run)
        assert run.status == "failed"
        assert run.failure_code == "gpu_lost"
        assert vast.live_ids == []

    asyncio.run(go())


def test_preemption_race_with_completion_does_not_reopen_or_enqueue(db):
    async def go():
        _, _, run = _seed_run(db, allow_interruptible=True, run_id="run_race_done")
        vast = FakeVast(offers=[make_offer(2, "RTX 4090", 24, dph_usd=0.20, interruptible=True)])
        enqueued: list[tuple[str, str]] = []

        async def enqueue(fn: str, rid: str) -> None:
            enqueued.append((fn, rid))

        await lifecycle.start_run(db, vast, run.id, **START_KW)
        first_id = vast.created[0]["id"]
        now = datetime.now(UTC)
        lifecycle.record_events(db, run, [
            {"run_id": run.id, "seq": 1, "ts": now.isoformat(), "kind": "status", "status": "load_and_train"},
        ])
        db.refresh(run)
        assert run.status == "training"

        # Simulate concurrent runner completion during vast.show_instance().
        from sqlalchemy import update as sa_update

        orig_show = vast.show_instance

        async def racing_show(vid: int):
            db.execute(
                sa_update(Run)
                .where(Run.id == run.id)
                .values(status="ready", finished_at=now, progress=1.0, eta_seconds=0)
                .execution_options(synchronize_session=False)
            )
            db.commit()
            vast.set_state(vid, "exited")
            return await orig_show(vid)

        vast.show_instance = racing_show  # type: ignore[method-assign]
        await lifecycle.watchdog(db, vast, now=now + timedelta(minutes=1), enqueue=enqueue)

        db.expire_all()
        db.refresh(run)
        assert run.status == "ready"
        assert enqueued == []
        assert first_id in vast.destroyed

    asyncio.run(go())


def test_preemption_race_with_cancel_does_not_reopen_or_enqueue(db):
    async def go():
        _, _, run = _seed_run(db, allow_interruptible=True, run_id="run_race_cancel")
        vast = FakeVast(offers=[make_offer(2, "RTX 4090", 24, dph_usd=0.20, interruptible=True)])
        enqueued: list[tuple[str, str]] = []

        async def enqueue(fn: str, rid: str) -> None:
            enqueued.append((fn, rid))

        await lifecycle.start_run(db, vast, run.id, **START_KW)
        first_id = vast.created[0]["id"]
        now = datetime.now(UTC)
        lifecycle.record_events(db, run, [
            {"run_id": run.id, "seq": 1, "ts": now.isoformat(), "kind": "status", "status": "load_and_train"},
        ])

        from sqlalchemy import update as sa_update

        orig_show = vast.show_instance

        async def racing_show(vid: int):
            db.execute(
                sa_update(Run)
                .where(Run.id == run.id)
                .values(cancel_requested=True)
                .execution_options(synchronize_session=False)
            )
            db.commit()
            vast.set_state(vid, "exited")
            return await orig_show(vid)

        vast.show_instance = racing_show  # type: ignore[method-assign]
        await lifecycle.watchdog(db, vast, now=now + timedelta(minutes=1), enqueue=enqueue)

        db.expire_all()
        db.refresh(run)
        assert run.status != "preempted"
        assert enqueued == []
        assert first_id in vast.destroyed

    asyncio.run(go())
