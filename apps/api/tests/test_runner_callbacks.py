"""The routes a rented GPU calls: progress events and the training file download."""

import asyncio
from datetime import UTC, datetime

import httpx
import pytest
import respx

from tests.fakes.vast import FakeVast, make_offer
from tests.helpers_runs import chat_line, connect_hf, connect_vast, setup_admin, upload
from tuneflow_api.models import Instance, Run
from tuneflow_api.routers.runs import get_enqueue
from tuneflow_api.runs import lifecycle
from tuneflow_api.runs.tokens import run_token


@pytest.fixture()
def enqueued(app):
    jobs: list[tuple[str, str]] = []

    async def fake_enqueue(function: str, run_id: str) -> None:
        jobs.append((function, run_id))

    app.dependency_overrides[get_enqueue] = lambda: fake_enqueue
    # Hugging Face: every repository name is still free (hf_repos.py checks it before a run is accepted).
    with respx.mock(assert_all_called=False) as hf:
        hf.get(url__startswith="https://huggingface.co/api/models/").mock(return_value=httpx.Response(404))
        yield jobs
    app.dependency_overrides.clear()


@pytest.fixture()
def queued_run(client, enqueued):
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    ds = upload(client, chat_line() + "\n").json()["id"]
    r = client.post("/api/runs", json={"name": "Bot", "dataset_id": ds, "model_id": "llama-3.2-3b",
                                       "max_spend_usd": 2.0, "hf_repo": "team/bot"})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def token(app, run_id):
    """The Bearer token for the events route."""
    return run_token(app.state.keys.hmac_key, run_id, "events")


def data_token(app, run_id):
    """The token in the training file URL."""
    return run_token(app.state.keys.hmac_key, run_id, "data")


def ev(run_id, seq, kind, **fields):
    return {"run_id": run_id, "seq": seq, "ts": datetime.now(UTC).isoformat(), "kind": kind, **fields}


def post(client, run_id, events, tok):
    headers = {"Authorization": f"Bearer {tok}"} if tok is not None else {}
    return client.post(f"/api/runner/runs/{run_id}/events", json={"events": events}, headers=headers)


def boot(app, run_id):
    db = app.state.session_factory()
    vast = FakeVast(offers=[make_offer(1)])
    asyncio.run(lifecycle.start_run(db, vast, run_id, public_url="https://tf.example.com", image="img",
                                    hmac_key=app.state.keys.hmac_key, team_cap_usd=5.0, hf_token="hf_test_token"))
    db.close()
    return vast


def run_row(app, run_id) -> Run:
    db = app.state.session_factory()
    try:
        return db.get(Run, run_id)
    finally:
        db.close()


def test_runner_callback_rejects_bad_token_and_replays(client, app, queued_run, enqueued):
    rid = queued_run
    boot(app, rid)
    good = token(app, rid)

    # Forged: no token, a wrong token, another run's token, an unknown run.
    assert post(client, rid, [ev(rid, 0, "status", status="starting")], None).status_code == 401
    assert post(client, rid, [ev(rid, 0, "status", status="starting")], "0" * 64).status_code == 401
    assert post(client, rid, [ev(rid, 0, "status", status="starting")], token(app, "run_other")).status_code == 401
    assert post(client, "run_nope", [ev("run_nope", 0, "log", line="x")], token(app, "run_nope")).status_code == 401
    assert client.get(f"/api/runs/{rid}/events").json() == []

    # Replayed: the same seq twice is stored once.
    batch = [ev(rid, 0, "status", status="starting"), ev(rid, 1, "log", line="hello")]
    assert post(client, rid, batch, good).json() == {"ok": True}
    assert post(client, rid, batch, good).json() == {"ok": True}
    assert [e["seq"] for e in client.get(f"/api/runs/{rid}/events").json()] == [0, 1]
    # An event claiming another run id is not accepted under this run.
    assert post(client, rid, [ev("run_other", 2, "log", line="sneaky")], good).status_code == 400

    # Finished runs stay finished.
    assert post(client, rid, [ev(rid, 2, "failure", code="out_of_memory", detail="OOM"),
                              ev(rid, 3, "status", status="failed")], good).status_code == 200
    assert run_row(app, rid).status == "failed"
    assert post(client, rid, [ev(rid, 4, "status", status="load_and_train"),
                              ev(rid, 5, "status", status="succeeded")], good).status_code == 200
    row = run_row(app, rid)
    assert row.status == "failed" and row.failure_code == "out_of_memory"


def test_invalid_event_body_is_rejected(client, app, queued_run):
    rid = queued_run
    r = post(client, rid, [{"run_id": rid, "seq": 0, "kind": "status", "status": "dancing", "ts": "x"}], token(app, rid))
    assert r.status_code == 422


def test_happy_path_events_reach_ready_and_destroy(client, app, queued_run, enqueued):
    rid = queued_run
    vast = boot(app, rid)
    assert run_row(app, rid).status == "booting"
    [iid] = vast.live_ids
    tok = token(app, rid)

    def send(*events):
        r = post(client, rid, list(events), tok)
        assert r.status_code == 200, r.text

    send(ev(rid, 0, "status", status="starting"), ev(rid, 1, "heartbeat", gpu_util=10.0))
    send(ev(rid, 2, "status", status="prepare_data"), ev(rid, 3, "status", status="load_and_train"))
    assert run_row(app, rid).status == "training"
    send(ev(rid, 4, "metric", step=10, values={"loss": 2.0, "progress": 0.5}))
    detail = client.get(f"/api/runs/{rid}").json()
    assert detail["progress"] == 0.5 and detail["stage"] == "load_and_train"
    assert detail["metrics"] == [{"step": 10, "loss": 2.0, "eval_loss": None}]
    assert detail["eta_seconds"] is not None
    send(ev(rid, 5, "status", status="evaluate"))
    assert run_row(app, rid).status == "checking"
    send(ev(rid, 6, "status", status="export_gguf"),
         ev(rid, 7, "artifact", artifact_kind="gguf", uri="hf://team/bot/bot.gguf", size_bytes=123))
    assert run_row(app, rid).status == "exporting"
    send(ev(rid, 8, "status", status="upload"))
    assert run_row(app, rid).status == "saving"
    send(ev(rid, 9, "status", status="succeeded"))

    row = run_row(app, rid)
    assert row.status == "ready" and row.finished_at is not None and row.progress == 1.0
    assert ("teardown_run", rid) in enqueued
    # Heartbeats keep the machine alive but are not shown.
    assert all(e["kind"] != "heartbeat" for e in client.get(f"/api/runs/{rid}/events").json())

    # The worker job shuts the GPU down.
    db = app.state.session_factory()
    asyncio.run(lifecycle.finish_run(db, vast, rid))
    assert vast.live_ids == [] and iid in vast.destroyed
    assert db.query(Instance).filter_by(run_id=rid).one().status == "destroyed"
    db.close()
    detail = client.get(f"/api/runs/{rid}").json()
    assert detail["status"] == "ready" and detail["can_cancel"] is False
    assert detail["artifacts"] == [{"kind": "gguf", "uri": "hf://team/bot/bot.gguf", "size_bytes": 123, "meta": {}}]


def test_runner_can_download_its_data_with_token(client, app, queued_run):
    rid = queued_run
    r = client.get(f"/api/runner/runs/{rid}/data", params={"token": data_token(app, rid)})
    assert r.status_code == 200 and r.text == chat_line() + "\n"
    assert client.get(f"/api/runner/runs/{rid}/data", params={"token": "bad"}).status_code == 401
    assert client.get(f"/api/runner/runs/{rid}/data").status_code == 401


def test_runner_routes_work_through_the_tunnel(client, app, queued_run):
    rid = queued_run
    r = client.get(f"/api/runner/runs/{rid}/data", params={"token": data_token(app, rid)},
                   headers={"cf-connecting-ip": "1.2.3.4"})
    assert r.status_code == 200
    assert client.get(f"/api/runs/{rid}", headers={"cf-connecting-ip": "1.2.3.4"}).status_code == 404


def test_data_token_and_events_token_only_work_on_their_own_route(client, app, queued_run):
    """A data URL that leaks into proxy or tunnel logs must not let anyone post events, and vice versa."""
    rid = queued_run
    boot(app, rid)
    assert data_token(app, rid) != token(app, rid)
    r = post(client, rid, [ev(rid, 0, "status", status="starting")], data_token(app, rid))
    assert r.status_code == 401
    assert client.get(f"/api/runner/runs/{rid}/data", params={"token": token(app, rid)}).status_code == 401
    assert post(client, rid, [ev(rid, 0, "status", status="starting")], token(app, rid)).status_code == 200
    assert client.get(f"/api/runner/runs/{rid}/data", params={"token": data_token(app, rid)}).status_code == 200


def test_data_url_in_jobspec_carries_the_data_token_only(client, app, queued_run):
    rid = queued_run
    vast = boot(app, rid)
    [created] = vast.created
    import base64
    import json

    spec = json.loads(base64.b64decode(created["env"]["TF_JOBSPEC_B64"]))
    assert spec["data"]["url"].endswith(f"?token={data_token(app, rid)}")
    assert created["env"]["TF_CALLBACK_TOKEN"] == token(app, rid)
    assert token(app, rid) not in created["env"]["TF_JOBSPEC_B64"]


@pytest.mark.parametrize("final", ["ready", "failed", "cancelled"])
def test_data_download_refused_once_the_run_ended(client, app, queued_run, final):
    rid = queued_run
    db = app.state.session_factory()
    run = db.get(Run, rid)
    lifecycle.finalize(db, run, final)
    db.close()
    assert client.get(f"/api/runner/runs/{rid}/data", params={"token": data_token(app, rid)}).status_code == 404


def test_post_completion_events_ignored_during_grace_and_refused_after(client, app, queued_run, enqueued):
    from datetime import timedelta

    from tuneflow_api.routers.runner import COMPARE_GRACE

    rid = queued_run
    boot(app, rid)
    tok = token(app, rid)

    # Normal training + completion.
    assert post(client, rid, [
        ev(rid, 0, "status", status="load_and_train"),
        ev(rid, 1, "metric", step=10, values={"loss": 1.5, "progress": 0.5}),
        ev(rid, 2, "status", status="succeeded"),
    ], tok).status_code == 200
    assert run_row(app, rid).status == "ready"
    before_events = client.get(f"/api/runs/{rid}/events").json()
    before_detail = client.get(f"/api/runs/{rid}").json()
    assert before_detail["metrics"] == [{"step": 10, "loss": 1.5, "eval_loss": None}]
    assert before_detail["skipped"] == []

    # During grace: fake metric + fake skipped status must not be stored or corrupt metrics/skipped.
    r_grace = post(client, rid, [
        ev(rid, 3, "metric", step=99, values={"loss": 99.0, "progress": 0.1}),
        ev(rid, 4, "status", status="succeeded", message="skipped: merge, export_gguf"),
    ], tok)
    assert r_grace.status_code == 200
    assert client.get(f"/api/runs/{rid}/events").json() == before_events
    after_detail = client.get(f"/api/runs/{rid}").json()
    assert after_detail["metrics"] == before_detail["metrics"]
    assert after_detail["skipped"] == []

    # Past grace: refused with 409 and plain message.
    db = app.state.session_factory()
    run = db.get(Run, rid)
    run.finished_at = datetime.now(UTC) - COMPARE_GRACE - timedelta(seconds=10)
    db.commit()
    db.close()

    r_late = post(client, rid, [ev(rid, 5, "log", line="late spam")], tok)
    assert r_late.status_code == 409
    assert "ended" in r_late.json()["detail"].lower()
