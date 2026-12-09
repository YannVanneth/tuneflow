"""Easier paths and lists that scale: paging and filtering trainings, the owner on projects, exporting a build
twice, never suggesting fewer than 10 examples, and the plain name of the budget step."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from tests.helpers_builds import add_examples, make_build
from tests.helpers_runs import add_member, login, login_admin, make_dataset, setup_admin
from tuneflow_api.builds.estimate import EXPLAIN
from tuneflow_api.models import Dataset, Run, User
from tuneflow_api.workflows.registry import NODE_TYPE_BY_ID


def uid_of(app, email: str) -> int:
    db = app.state.session_factory()
    uid = db.scalar(select(User.id).where(User.email == email))
    db.close()
    return uid


# --- GET /api/runs: paging and status ----------------------------------------------------------------------


@pytest.fixture()
def many_runs(app, client, data_dir):
    """25 runs of the admin, newest last-made: 5 running, 10 ready, 5 failed, 5 cancelled."""
    setup_admin(client)
    db = app.state.session_factory()
    admin = db.scalar(select(User).where(User.role == "admin"))
    ds = make_dataset(db, admin, data_dir)
    now = datetime.now(UTC)
    statuses = ["training"] * 5 + ["ready"] * 10 + ["failed"] * 5 + ["cancelled"] * 5
    for i, status in enumerate(statuses):
        db.add(Run(id=f"run_{i:02d}", user_id=admin.id, name=f"Run {i}", dataset_id=ds.id, model_id="llama-3.2-3b",
                   effort="standard", status=status, cost_cap_usd=1.0, created_at=now - timedelta(minutes=100 - i)))
    db.commit()
    db.close()
    return statuses


def ids(r) -> list[str]:
    assert r.status_code == 200, r.text
    return [x["id"] for x in r.json()]


def test_runs_list_without_params_is_unchanged(client, many_runs):
    got = ids(client.get("/api/runs"))
    assert len(got) == 25 and got[0] == "run_24" and got[-1] == "run_00"


def test_runs_list_pages_with_limit_and_offset(client, many_runs):
    assert ids(client.get("/api/runs?limit=20")) == [f"run_{i:02d}" for i in range(24, 4, -1)]
    assert ids(client.get("/api/runs?limit=20&offset=20")) == [f"run_{i:02d}" for i in range(4, -1, -1)]
    assert client.get("/api/runs?limit=0").status_code == 422
    assert client.get("/api/runs?offset=-1").status_code == 422


def test_runs_list_filters_by_status(client, many_runs):
    assert len(ids(client.get("/api/runs?status=running"))) == 5
    assert len(ids(client.get("/api/runs?status=done"))) == 10
    assert ids(client.get("/api/runs?status=failed&limit=2")) == ["run_19", "run_18"]
    assert len(ids(client.get("/api/runs?status=stopped"))) == 5
    assert len(ids(client.get("/api/runs?status=all"))) == 25
    assert client.get("/api/runs?status=nope").status_code == 422


def test_runs_list_paging_still_hides_other_members_runs(app, client, many_runs):
    add_member(client, "m@example.com")
    login(client, "m@example.com")
    assert ids(client.get("/api/runs?limit=5&status=done")) == []


# --- projects list shows the owner -------------------------------------------------------------------------


def test_projects_list_names_the_owner(client):
    setup_admin(client)
    add_member(client, "a@example.com")
    login(client, "a@example.com")
    assert client.post("/api/workflows", json={"name": "A's", "template_id": "custom"}).status_code == 201
    login_admin(client)
    [p] = client.get("/api/workflows").json()
    assert p["owner_name"] == "a"


# --- exporting a build twice (GitHub issue #27) ------------------------------------------------------------


@pytest.fixture()
def member(app, client):
    setup_admin(client)
    add_member(client, "m@example.com")
    login(client, "m@example.com")
    return uid_of(app, "m@example.com")


def reviewing(app, uid: int, n: int) -> str:
    db = app.state.session_factory()
    b = make_build(db, db.get(User, uid), status="reviewing")
    add_examples(db, b.id, n)
    bid = b.id
    db.close()
    return bid


def n_datasets(app) -> int:
    db = app.state.session_factory()
    n = len(db.scalars(select(Dataset)).all())
    db.close()
    return n


def test_export_twice_reuses_the_dataset(app, client, member):
    bid = reviewing(app, member, 12)
    first = client.post(f"/api/builds/{bid}/export").json()
    second = client.post(f"/api/builds/{bid}/export").json()
    assert second["id"] == first["id"] and second["n_examples"] == 12
    assert n_datasets(app) == 1


def test_export_after_changes_updates_the_same_dataset(app, client, member, data_dir):
    bid = reviewing(app, member, 12)
    first = client.post(f"/api/builds/{bid}/export").json()
    db = app.state.session_factory()
    add_examples(db, bid, 3)
    db.close()
    second = client.post(f"/api/builds/{bid}/export").json()
    assert second["id"] == first["id"] and second["n_examples"] == 15
    assert n_datasets(app) == 1
    text = (data_dir / "datasets" / f"{first['id']}.jsonl").read_text().splitlines()
    assert len(text) == 15


def test_export_after_changes_keeps_a_file_a_training_already_used(app, client, member, data_dir):
    bid = reviewing(app, member, 12)
    first = client.post(f"/api/builds/{bid}/export").json()
    db = app.state.session_factory()
    db.add(Run(id="run_used", user_id=member, name="Used", dataset_id=first["id"], model_id="llama-3.2-3b",
               effort="standard", status="ready", cost_cap_usd=1.0))
    db.commit()
    add_examples(db, bid, 3)
    db.close()
    second = client.post(f"/api/builds/{bid}/export").json()
    assert second["id"] != first["id"] and second["n_examples"] == 15
    assert len((data_dir / "datasets" / f"{first['id']}.jsonl").read_text().splitlines()) == 12
    # Unchanged since then: the newest file is used again.
    assert client.post(f"/api/builds/{bid}/export").json()["id"] == second["id"]
    assert n_datasets(app) == 2


# --- never suggest fewer than 10 examples ------------------------------------------------------------------


def test_estimate_for_tiny_files_suggests_at_least_ten(app, client, member):
    db = app.state.session_factory()
    b = make_build(db, db.get(User, member), n_sources=1, chunks_per_source=1)  # one short piece of text
    bid = b.id
    db.close()
    est = client.get(f"/api/builds/{bid}/estimate").json()
    assert est["n_examples"] >= 10
    small = EXPLAIN["small_files"].format(n=est["n_examples"])
    assert small in est["explanations"]
    # What the page then sends is accepted.
    r = client.post(f"/api/builds/{bid}/generate", json={"target_examples": est["n_examples"]})
    assert r.status_code != 422, r.text


# --- the budget step's plain name --------------------------------------------------------------------------


def test_budget_step_is_called_budget_and_computer():
    step = NODE_TYPE_BY_ID["compute"]
    assert step.label == "Budget & computer"
    assert step.help == ("How much this training may spend. We rent a strong computer for it and give it back "
                         "when done.")


# --- training files carry their date -----------------------------------------------------------------------


def test_training_files_show_when_they_were_made(app, client, member):
    from tests.helpers_runs import chat_line, upload

    up = upload(client, "\n".join(chat_line(f"q{i}", f"a{i}") for i in range(12)) + "\n").json()
    assert up["created_at"]
    [listed] = client.get("/api/datasets").json()
    assert listed["created_at"] and client.get(f"/api/datasets/{up['id']}").json()["created_at"]
    bid = reviewing(app, member, 12)
    assert client.post(f"/api/builds/{bid}/export").json()["created_at"]
