"""Use this to train: reviewed examples become an M3 training file plus the held-out test questions."""

import json
from pathlib import Path

import pytest
from sqlalchemy import select

from tests.helpers_builds import add_examples, make_build
from tests.helpers_runs import add_member, login, setup_admin
from tuneflow_api.models import BuildExample, Dataset, DatasetBuild, User


@pytest.fixture()
def member(app, client):
    setup_admin(client)
    add_member(client, "m@example.com")
    login(client, "m@example.com")
    db = app.state.session_factory()
    uid = db.scalar(select(User.id).where(User.email == "m@example.com"))
    db.close()
    return uid


def reviewing(app, uid, n: int) -> tuple[str, list[int]]:
    db = app.state.session_factory()
    b = make_build(db, db.get(User, uid), status="reviewing")
    rows = add_examples(db, b.id, n)
    ids = [r.id for r in rows]
    bid = b.id
    db.close()
    return bid, ids


def test_export_writes_jsonl_and_questions(app, client, member, data_dir):
    bid, ids = reviewing(app, member, 14)
    db = app.state.session_factory()
    for r in db.scalars(select(BuildExample).where(BuildExample.id.in_(ids[:2]))):
        r.is_test = True
    db.commit()
    db.close()

    r = client.post(f"/api/builds/{bid}/export")
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["format"] == "chat" and out["n_examples"] == 12 and out["n_tokens"] > 0
    assert out["filename"].endswith(".jsonl")

    lines = (Path(data_dir) / "datasets" / f"{out['id']}.jsonl").read_text().splitlines()
    assert len(lines) == 12
    first = json.loads(lines[0])
    assert first == {"messages": [{"role": "user", "content": "Question number 2 about topic 14?"},
                                  {"role": "assistant", "content": "Answer number 2: the details for topic 14 are here."}]}
    questions = (Path(data_dir) / "datasets" / f"{out['id']}.questions.jsonl").read_text().splitlines()
    assert [json.loads(q) for q in questions] == [{"question": "Question number 0 about topic 0?"},
                                                   {"question": "Question number 1 about topic 7?"}]

    db = app.state.session_factory()
    ds = db.get(Dataset, out["id"])
    assert ds.user_id == member and ds.format == "chat" and ds.n_examples == 12
    assert db.get(DatasetBuild, bid).dataset_id == out["id"]
    db.close()


def test_export_skips_disliked_and_deleted(app, client, member, data_dir):
    bid, ids = reviewing(app, member, 13)
    db = app.state.session_factory()
    rows = {r.id: r for r in db.scalars(select(BuildExample).where(BuildExample.build_id == bid))}
    rows[ids[0]].rating = -1
    rows[ids[1]].deleted = True
    rows[ids[2]].is_test = True
    rows[ids[2]].rating = -1  # a disliked test question is left out too
    rows[ids[3]].rating = 1
    db.commit()
    db.close()
    out = client.post(f"/api/builds/{bid}/export").json()
    assert out["n_examples"] == 10
    text = (Path(data_dir) / "datasets" / f"{out['id']}.jsonl").read_text()
    assert "Question number 0 " not in text and "Question number 1 " not in text
    assert "Question number 2 " not in text and "Question number 3 " in text
    questions = Path(data_dir) / "datasets" / f"{out['id']}.questions.jsonl"
    assert not questions.exists() or questions.read_text() == ""


def test_export_needs_ten_examples(app, client, member):
    bid, ids = reviewing(app, member, 11)
    db = app.state.session_factory()
    db.get(BuildExample, ids[0]).rating = -1
    db.get(BuildExample, ids[1]).deleted = True
    db.commit()
    db.close()
    r = client.post(f"/api/builds/{bid}/export")
    assert r.status_code == 400
    detail = r.json()["detail"]
    assert "9" in detail and "10" in detail and "Exception" not in detail


def test_export_only_after_review(app, client, member):
    db = app.state.session_factory()
    b = make_build(db, db.get(User, member), status="ready")
    bid = b.id
    db.close()
    assert client.post(f"/api/builds/{bid}/export").status_code == 409
