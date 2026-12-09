import json
from datetime import UTC, datetime

import httpx
import pytest
import respx

from tests.helpers_runs import (
    add_member,
    chat_line,
    connect_hf,
    connect_vast,
    login,
    login_admin,
    setup_admin,
    upload,
)
from tuneflow_api.models import Artifact, Run, RunEvent
from tuneflow_api.routers.runs import get_enqueue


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


def new_run(client, dataset_id: str, **kw):
    body = {"name": "Support bot", "dataset_id": dataset_id, "model_id": "llama-3.2-3b", "effort": "quick",
            "max_spend_usd": 2.0, "hf_repo": "team/bot"}
    body.update(kw)
    return client.post("/api/runs", json=body)


def dataset(client) -> str:
    r = upload(client, chat_line() + "\n")
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_create_run_queues_and_enqueues(client, enqueued):
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    r = new_run(client, dataset(client))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "queued" and body["can_cancel"] is True
    assert body["model_label"] == "Small & cheap" and body["owner_name"] == "Admin"
    assert body["cost_cap_usd"] == 2.0 and body["spent_usd"] == 0
    assert body["dataset_name"] == "data.jsonl"
    assert enqueued == [("start_run", body["id"])]


def test_start_run_rejected_when_vast_not_connected(client, enqueued):
    setup_admin(client)
    r = new_run(client, dataset(client))
    assert r.status_code == 400
    assert "Vast.ai" in r.json()["detail"] and "Settings" in r.json()["detail"]
    assert enqueued == []


def test_start_run_rejected_over_monthly_budget(client, enqueued):
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    add_member(client, budget=1.5)
    login(client, "m@example.com")
    r = new_run(client, dataset(client), max_spend_usd=2.0)
    assert r.status_code == 400
    assert "budget" in r.json()["detail"] and "$1.50" in r.json()["detail"]
    assert enqueued == []


def test_budget_counts_other_active_runs(client, enqueued, app):
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    add_member(client, budget=5.0)
    login(client, "m@example.com")
    ds = dataset(client)
    assert new_run(client, ds, max_spend_usd=3.0).status_code == 201
    r = new_run(client, ds, max_spend_usd=3.0)  # 3 + 3 > 5, though nothing is spent yet
    assert r.status_code == 400 and "$2.00" in r.json()["detail"]


def test_start_run_rejected_over_team_cap(client, enqueued):
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    r = new_run(client, dataset(client), max_spend_usd=6.0)  # team default is $5
    assert r.status_code == 400 and "$5.00" in r.json()["detail"]


def test_start_run_rejects_unknown_model_or_dataset(client, enqueued):
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    assert new_run(client, dataset(client), model_id="gpt-17").status_code == 400
    assert new_run(client, "ds_nope").status_code == 400


def test_hf_repo_needs_a_token(client, enqueued):
    setup_admin(client)
    connect_vast(client)
    r = new_run(client, dataset(client), hf_repo="team/bot")
    assert r.status_code == 400 and "Hugging Face" in r.json()["detail"]


def test_member_cannot_see_others_runs(client, enqueued):
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    add_member(client, "a@example.com")
    add_member(client, "b@example.com")
    login(client, "a@example.com")
    ds_a = dataset(client)
    run_a = new_run(client, ds_a).json()["id"]
    login(client, "b@example.com")
    assert client.get("/api/runs").json() == []
    assert client.get(f"/api/runs/{run_a}").status_code == 404
    assert client.get(f"/api/runs/{run_a}/events").status_code == 404
    assert client.post(f"/api/runs/{run_a}/cancel").status_code == 404
    assert new_run(client, ds_a).status_code == 400  # someone else's dataset
    login_admin(client)
    assert [r["id"] for r in client.get("/api/runs").json()] == [run_a]
    assert client.get(f"/api/runs/{run_a}").json()["owner_name"] == "a"


def test_runs_list_newest_first(client, enqueued):
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    ds = dataset(client)
    first = new_run(client, ds, name="first", max_spend_usd=1).json()["id"]
    second = new_run(client, ds, name="second", max_spend_usd=1).json()["id"]
    assert [r["id"] for r in client.get("/api/runs").json()] == [second, first]


def test_failure_detail_admin_only(client, enqueued, app):
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    add_member(client)
    login(client, "m@example.com")
    run_id = new_run(client, dataset(client)).json()["id"]
    db = app.state.session_factory()
    run = db.get(Run, run_id)
    run.status, run.failure_code, run.failure_detail = "failed", "out_of_memory", "CUDA OOM at step 12"
    run.finished_at = datetime.now(UTC)
    db.commit()
    db.close()

    failure = client.get(f"/api/runs/{run_id}").json()["failure"]
    assert failure["title"] == "The GPU ran out of memory"
    assert failure["detail"] is None
    login_admin(client)
    assert client.get(f"/api/runs/{run_id}").json()["failure"]["detail"] == "CUDA OOM at step 12"


def test_cancel_queued_run_is_immediate(client, enqueued):
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    run_id = new_run(client, dataset(client)).json()["id"]
    r = client.post(f"/api/runs/{run_id}/cancel")
    assert r.status_code == 200
    assert r.json()["status"] == "cancelled" and r.json()["can_cancel"] is False
    assert ("cancel_run", run_id) not in enqueued  # no machine to shut down


def test_cancel_running_run_asks_the_worker(client, enqueued, app):
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    run_id = new_run(client, dataset(client)).json()["id"]
    db = app.state.session_factory()
    db.get(Run, run_id).status = "training"
    db.commit()
    db.close()
    r = client.post(f"/api/runs/{run_id}/cancel")
    assert r.status_code == 200 and r.json()["can_cancel"] is False
    assert ("cancel_run", run_id) in enqueued


def test_events_and_detail_show_progress(client, enqueued, app):
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    run_id = new_run(client, dataset(client)).json()["id"]
    db = app.state.session_factory()
    now = datetime.now(UTC)
    for seq, kind, data in [
        (0, "status", {"status": "starting"}),
        (1, "log", {"line": "loading"}),
        (2, "metric", {"step": 5, "values": {"loss": 1.5, "progress": 0.1}}),
        (3, "metric", {"step": 10, "values": {"loss": 1.2, "eval_loss": 1.3}}),
    ]:
        db.add(RunEvent(run_id=run_id, seq=seq, kind=kind, ts=now, data_json=json.dumps(data)))
    db.add(Artifact(run_id=run_id, kind="gguf", uri="hf://team/bot/model.gguf", size_bytes=10, meta_json="{}"))
    db.commit()
    db.close()

    events = client.get(f"/api/runs/{run_id}/events").json()
    assert [e["seq"] for e in events] == [0, 1, 2, 3]
    assert [e["seq"] for e in client.get(f"/api/runs/{run_id}/events?after=1&limit=1").json()] == [2]
    detail = client.get(f"/api/runs/{run_id}").json()
    assert detail["metrics"] == [{"step": 5, "loss": 1.5, "eval_loss": None},
                                 {"step": 10, "loss": 1.2, "eval_loss": 1.3}]
    assert detail["artifacts"][0]["kind"] == "gguf"


def test_runs_need_sign_in(client):
    assert client.get("/api/runs").status_code == 401


def test_events_after_minus_one_returns_from_seq_zero(client, enqueued, app):
    """The run page starts polling with after=-1 because runner seq starts at 0."""
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    run_id = new_run(client, dataset(client)).json()["id"]
    db = app.state.session_factory()
    db.add(RunEvent(run_id=run_id, seq=0, kind="status", ts=datetime.now(UTC), data_json='{"status": "starting"}'))
    db.commit()
    db.close()
    r = client.get(f"/api/runs/{run_id}/events", params={"after": -1})
    assert r.status_code == 200 and [e["seq"] for e in r.json()] == [0]
    assert client.get(f"/api/runs/{run_id}/events", params={"after": 0}).json() == []


def test_limits_tell_members_the_team_limit_and_their_free_budget(client, enqueued):
    """Members can't read GET /api/settings, so the new-run page asks here for the default spending limit."""
    assert client.get("/api/runs/limits").status_code == 401
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    assert client.put("/api/settings/defaults", json={"run_max_spend_usd": 3.5}).status_code == 200
    add_member(client, budget=10.0)
    login(client, "m@example.com")
    r = client.get("/api/runs/limits")
    assert r.status_code == 200, r.text
    assert r.json()["run_max_spend_usd"] == 3.5 and r.json()["remaining_budget_usd"] == 10.0
    # An active run's cap is held back from the budget, exactly as POST /api/runs counts it.
    assert new_run(client, dataset(client), max_spend_usd=3.0).status_code == 201
    assert client.get("/api/runs/limits").json()["remaining_budget_usd"] == 7.0


def test_failure_event_detail_admin_only(client, enqueued, app):
    """The technical log must not show members the failure detail that GET /api/runs/{id} hides from them."""
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    add_member(client)
    login(client, "m@example.com")
    run_id = new_run(client, dataset(client)).json()["id"]
    db = app.state.session_factory()
    db.add(RunEvent(run_id=run_id, seq=0, kind="failure", ts=datetime.now(UTC),
                    data_json=json.dumps({"code": "out_of_memory", "detail": "CUDA OOM at step 12"})))
    db.commit()
    db.close()

    [event] = client.get(f"/api/runs/{run_id}/events").json()
    assert event["data"] == {"code": "out_of_memory"}
    login_admin(client)
    [event] = client.get(f"/api/runs/{run_id}/events").json()
    assert event["data"]["detail"] == "CUDA OOM at step 12"
