"""Before/after compare answers: runner upload, reading with vote summary, and owner-only voting."""

from datetime import UTC, datetime, timedelta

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
from tests.test_runner_callbacks import boot, data_token, enqueued, queued_run, token  # noqa: F401
from tuneflow_api.models import Run


def _post_compare(client, run_id: str, rows: list[dict], tok: str | None):
    headers = {"Authorization": f"Bearer {tok}"} if tok is not None else {}
    return client.post(f"/api/runner/runs/{run_id}/compare", json={"rows": rows}, headers=headers)


def _sample_rows(n: int = 3) -> list[dict]:
    return [
        {"question": f"Question {i}?", "before": f"Old answer {i}", "after": f"Better answer {i}"}
        for i in range(n)
    ]


def test_runner_compare_auth_and_idempotent_replace(client, app, queued_run):  # noqa: F811
    rid = queued_run
    boot(app, rid)
    good = token(app, rid)

    # Missing, wrong, wrong-purpose, another run's token, or unknown run -> 401.
    assert _post_compare(client, rid, _sample_rows(1), None).status_code == 401
    assert _post_compare(client, rid, _sample_rows(1), "0" * 64).status_code == 401
    assert _post_compare(client, rid, _sample_rows(1), data_token(app, rid)).status_code == 401
    assert _post_compare(client, rid, _sample_rows(1), token(app, "run_other")).status_code == 401
    assert _post_compare(client, "run_nope", _sample_rows(1), token(app, "run_nope")).status_code == 401

    # Valid post stores rows.
    r = _post_compare(client, rid, _sample_rows(2), good)
    assert r.status_code == 200, r.text
    assert r.json() == {"ok": True, "count": 2}

    # Re-posting replaces the rows idempotently.
    r2 = _post_compare(client, rid, _sample_rows(3), good)
    assert r2.status_code == 200, r2.text
    assert r2.json() == {"ok": True, "count": 3}

    got = client.get(f"/api/runs/{rid}/compare")
    assert got.status_code == 200, got.text
    body = got.json()
    assert len(body["rows"]) == 3
    assert [row["idx"] for row in body["rows"]] == [0, 1, 2]
    assert body["rows"][2]["question"] == "Question 2?"
    assert body["summary"] == {"total": 3, "voted": 0, "after": 0, "before": 0, "same": 0}


def test_runner_compare_caps_payload_validation(client, app, queued_run):  # noqa: F811
    rid = queued_run
    boot(app, rid)
    good = token(app, rid)

    # More than 200 rows rejected.
    assert _post_compare(client, rid, _sample_rows(201), good).status_code == 422
    # Answer longer than 8,000 chars rejected.
    too_long = [{"question": "Q?", "before": "x" * 8001, "after": "ok"}]
    assert _post_compare(client, rid, too_long, good).status_code == 422


def test_runner_compare_grace_and_ended_refusal(client, app, queued_run):  # noqa: F811
    rid = queued_run
    boot(app, rid)
    good = token(app, rid)

    # Run ended 1 minute ago: still within grace period, accepted.
    db = app.state.session_factory()
    run = db.get(Run, rid)
    run.status = "ready"
    run.finished_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    db.close()
    assert _post_compare(client, rid, _sample_rows(2), good).status_code == 200

    # Run ended 10 minutes ago: past grace period, refused.
    db = app.state.session_factory()
    run = db.get(Run, rid)
    run.finished_at = datetime.now(UTC) - timedelta(minutes=10)
    db.commit()
    db.close()
    r = _post_compare(client, rid, _sample_rows(1), good)
    assert r.status_code == 409

    # Previous rows remain intact.
    assert len(client.get(f"/api/runs/{rid}/compare").json()["rows"]) == 2


def test_compare_visibility_and_owner_only_voting(client, app, enqueued):  # noqa: F811
    setup_admin(client)
    connect_vast(client)
    connect_hf(client)
    add_member(client, "alice@example.com")
    add_member(client, "bob@example.com")

    # Alice creates a run.
    login(client, "alice@example.com")
    ds = upload(client, chat_line() + "\n").json()["id"]
    rid = client.post("/api/runs", json={
        "name": "Alice bot", "dataset_id": ds, "model_id": "llama-3.2-3b",
        "max_spend_usd": 2.0, "hf_repo": "alice/bot",
    }).json()["id"]
    boot(app, rid)
    assert _post_compare(client, rid, _sample_rows(3), token(app, rid)).status_code == 200

    # Alice sees her compare answers and can vote.
    got = client.get(f"/api/runs/{rid}/compare")
    assert got.status_code == 200
    assert got.json()["can_vote"] is True
    assert got.json()["run_name"] == "Alice bot"

    v0 = client.put(f"/api/runs/{rid}/compare/0/vote", json={"vote": "after"})
    assert v0.status_code == 200, v0.text
    assert v0.json()["vote"] == "after"
    assert v0.json()["summary"] == {"total": 3, "voted": 1, "after": 1, "before": 0, "same": 0}

    v1 = client.put(f"/api/runs/{rid}/compare/1/vote", json={"vote": "before"})
    assert v1.status_code == 200
    v2 = client.put(f"/api/runs/{rid}/compare/2/vote", json={"vote": "same"})
    assert v2.status_code == 200
    assert v2.json()["summary"] == {"total": 3, "voted": 3, "after": 1, "before": 1, "same": 1}

    # Clearing a vote with null works.
    cleared = client.put(f"/api/runs/{rid}/compare/1/vote", json={"vote": None})
    assert cleared.status_code == 200
    assert cleared.json()["summary"] == {"total": 3, "voted": 2, "after": 1, "before": 0, "same": 1}

    # Invalid vote value or unknown idx -> 422 / 404.
    assert client.put(f"/api/runs/{rid}/compare/0/vote", json={"vote": "maybe"}).status_code == 422
    assert client.put(f"/api/runs/{rid}/compare/99/vote", json={"vote": "after"}).status_code == 404

    # Bob (another member) cannot read or vote -> 404.
    login(client, "bob@example.com")
    assert client.get(f"/api/runs/{rid}/compare").status_code == 404
    assert client.put(f"/api/runs/{rid}/compare/0/vote", json={"vote": "after"}).status_code == 404

    # Admin can read (can_vote=False), but cannot vote -> 403.
    login_admin(client)
    admin_view = client.get(f"/api/runs/{rid}/compare")
    assert admin_view.status_code == 200
    assert admin_view.json()["can_vote"] is False
    assert len(admin_view.json()["rows"]) == 3
    admin_vote = client.put(f"/api/runs/{rid}/compare/0/vote", json={"vote": "before"})
    assert admin_vote.status_code == 403
