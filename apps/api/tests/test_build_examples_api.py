"""Price, make, review and "more like this" over HTTP. The AI is FakeLlm (or the demo AI); nothing is paid for."""

import pytest
from sqlalchemy import select

from tests.fakes.llm import FakeLlm
from tests.helpers_builds import add_examples, make_build
from tests.helpers_runs import add_member, login, login_admin, setup_admin
from tuneflow_api.builds.errors import BUILD_ERRORS
from tuneflow_api.core import config
from tuneflow_api.llm import demo as demo_mod
from tuneflow_api.llm.demo import demo_examples
from tuneflow_api.llm.types import LlmError
from tuneflow_api.models import BuildChunk, BuildExample, DatasetBuild, User
from tuneflow_api.routers.build_examples import get_llm_client, get_start_generation, inline_start


def demo_responder(schema, system, user):
    return demo_examples(system, user)


@pytest.fixture()
def member(app, client):
    setup_admin(client)
    add_member(client, "m@example.com")
    add_member(client, "other@example.com")
    login(client, "m@example.com")
    db = app.state.session_factory()
    uid = db.scalar(select(User.id).where(User.email == "m@example.com"))
    db.close()
    return uid


@pytest.fixture()
def fake(app):
    llm = FakeLlm(demo_responder)
    app.dependency_overrides[get_llm_client] = lambda: llm
    app.dependency_overrides[get_start_generation] = inline_start
    yield llm
    app.dependency_overrides.clear()


def session(app):
    return app.state.session_factory()


def build_for(app, uid, **kw) -> str:
    db = session(app)
    b = make_build(db, db.get(User, uid), **kw)
    bid = b.id
    db.close()
    return bid


def test_estimate_counts_pages_examples_and_price(app, client, member):
    bid = build_for(app, member, n_sources=2, chunks_per_source=2)  # 2 files x 3 pages, 4 pieces of text
    est = client.get(f"/api/builds/{bid}/estimate").json()
    assert est["n_pages"] == 6 and est["n_examples"] == 20  # 5 per piece by default
    assert 0 < est["usd"] < est["usd_high"] and est["model"] == "claude-haiku-5-5"
    assert est["minutes"] > 0 and est["explanations"]
    assert est["remaining_budget_usd"] == 20.0 and est["fits_monthly_budget"] is True
    assert all("token" not in e.lower() for e in est["explanations"])  # plain words

    more = client.get(f"/api/builds/{bid}/estimate?target=100").json()
    assert more["n_examples"] == 32 and more["usd"] > est["usd"]  # at most 8 per piece
    fewer = client.get(f"/api/builds/{bid}/estimate?target=10").json()
    assert fewer["n_examples"] == 12 and fewer["usd"] < est["usd"]  # 3 per piece, on 4 pieces... at least 3 each
    assert client.get(f"/api/builds/{bid}/estimate?target=3").status_code == 422

    # A model with no known price: the cost shows as $0 and says why.
    login_admin(client)
    assert client.put("/api/settings/llm", json={"provider": "openai_compatible", "base_url": "http://llm.local/v1",
                                                 "api_key": "k", "model": "my-local-model"}).status_code == 200
    login(client, "m@example.com")
    est = client.get(f"/api/builds/{bid}/estimate").json()
    assert est["usd"] == 0 and est["model"] == "my-local-model"
    assert any("price" in e.lower() for e in est["explanations"])
    # The admin can enter the price.
    login_admin(client)
    assert client.put("/api/settings/llm", json={"input_usd_per_mtok": 1.0, "output_usd_per_mtok": 3.0}
                      ).status_code == 200
    login(client, "m@example.com")
    assert client.get(f"/api/builds/{bid}/estimate").json()["usd"] > 0


def test_estimate_needs_text_and_ownership(app, client, member):
    db = session(app)
    other = db.scalar(select(User).where(User.email == "other@example.com"))
    make_build(db, other, build_id="bld_other")
    db.add(DatasetBuild(id="bld_empty", user_id=member, name="e", goal="brand_voice", status="draft"))
    db.commit()
    db.close()
    r = client.get("/api/builds/bld_other/estimate")
    assert r.status_code == 404 and "could not be found" in r.json()["detail"]
    r = client.get("/api/builds/bld_empty/estimate")
    assert r.status_code == 400 and "file" in r.json()["detail"].lower()
    # An admin may look at anyone's.
    login_admin(client)
    assert client.get("/api/builds/bld_other/estimate").status_code == 200


def test_generate_makes_examples_in_tests(app, client, member, fake):
    bid = build_for(app, member)
    r = client.post(f"/api/builds/{bid}/generate", json={"target_examples": 20})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "generating" and r.json()["target_examples"] == 20
    db = session(app)
    b = db.get(DatasetBuild, bid)
    assert b.status == "reviewing" and b.gen_cost_usd > 0
    db.close()
    page = client.get(f"/api/builds/{bid}/examples").json()
    assert page["total"] == 20 and len(page["items"]) == 20
    assert page["items"][0]["source_name"] in ("file0.pdf", "file1.pdf")
    # Once examples exist it can't be started again by accident.
    assert client.post(f"/api/builds/{bid}/generate", json={}).status_code == 409


def test_generate_refuses_plainly(app, client, member):
    bid = build_for(app, member)
    r = client.post(f"/api/builds/{bid}/generate", json={})
    assert r.status_code == 400 and r.json()["detail"] == BUILD_ERRORS["llm_not_connected"]

    llm = FakeLlm(demo_responder)
    app.dependency_overrides[get_llm_client] = lambda: llm
    app.dependency_overrides[get_start_generation] = inline_start
    try:
        db = session(app)
        db.get(User, member).monthly_budget_usd = 0.0
        db.commit()
        db.close()
        r = client.post(f"/api/builds/{bid}/generate", json={})
        assert r.status_code == 400 and r.json()["detail"] == BUILD_ERRORS["over_monthly_budget"]
        db = session(app)
        assert db.get(DatasetBuild, bid).status == "ready" and llm.requests == []
        db.close()
        draft = build_for(app, member, build_id="bld_draft", status="draft")
        assert client.post(f"/api/builds/{draft}/generate", json={}).status_code == 409
    finally:
        app.dependency_overrides.clear()


def test_generate_queues_a_worker_job(app, client, member, monkeypatch):
    bid = build_for(app, member)
    login_admin(client)
    client.put("/api/settings/llm", json={"provider": "anthropic", "api_key": "sk-ant-x", "model": "claude-haiku-5-5"})
    login(client, "m@example.com")
    queued = []

    class Pool:
        async def enqueue_job(self, *args):
            queued.append(args)

    app.state.arq_pool = Pool()
    r = client.post(f"/api/builds/{bid}/generate", json={})
    assert r.status_code == 200, r.text
    assert queued and queued[0][0] == "generate_build" and queued[0][1] == bid
    plan = queued[0][2]
    assert plan["per_chunk"] == 5 and len(plan["chunk_ids"]) == 4 and plan["cap_usd"] > 0


def test_demo_llm_needs_no_key(app, client, member, monkeypatch):
    monkeypatch.setattr(config, "DEMO_LLM", True)
    monkeypatch.setattr(demo_mod, "PAUSE_SECONDS", 0.0)
    bid = build_for(app, member)
    est = client.get(f"/api/builds/{bid}/estimate").json()
    assert est["usd"] == 0 and est["model"] == "demo"
    r = client.post(f"/api/builds/{bid}/generate", json={})
    assert r.status_code == 200, r.text
    db = session(app)
    b = db.get(DatasetBuild, bid)
    assert b.status == "reviewing" and b.gen_cost_usd == 0
    db.close()
    page = client.get(f"/api/builds/{bid}/examples").json()
    assert page["total"] == 20
    first = page["items"][0]["messages"]
    assert first[0]["role"] == "user" and first[1]["role"] == "assistant"


def reviewing_build(app, uid, n=12, **kw) -> tuple[str, list[int]]:
    bid = build_for(app, uid, status="reviewing")
    db = session(app)
    chunk_id = db.scalar(select(BuildChunk.id).where(BuildChunk.build_id == bid))
    rows = add_examples(db, bid, n, chunk_id=chunk_id, **kw)
    ids = [r.id for r in rows]
    db.close()
    return bid, ids


def test_list_filters(app, client, member):
    bid, ids = reviewing_build(app, member, n=6)
    db = session(app)
    rows = {r.id: r for r in db.scalars(select(BuildExample).where(BuildExample.build_id == bid))}
    rows[ids[0]].is_test = True
    rows[ids[1]].rating = 1
    rows[ids[2]].rating = -1
    rows[ids[3]].issues_json = '["duplicate"]'
    rows[ids[4]].deleted = True
    db.commit()
    db.close()

    def ids_for(f):
        return [e["id"] for e in client.get(f"/api/builds/{bid}/examples?filter={f}").json()["items"]]

    assert ids_for("all") == [ids[0], ids[1], ids[2], ids[3], ids[5]]
    assert ids_for("test") == [ids[0]]
    assert ids_for("liked") == [ids[1]]
    assert ids_for("disliked") == [ids[2]]
    assert ids_for("flagged") == [ids[3]]
    page = client.get(f"/api/builds/{bid}/examples?offset=1&limit=2").json()
    assert page["total"] == 5 and [e["id"] for e in page["items"]] == [ids[1], ids[2]]
    assert client.get(f"/api/builds/{bid}/examples?filter=bogus").status_code == 422
    assert client.get(f"/api/builds/{bid}/examples?limit=500").status_code == 422


def test_patch_edit_rechecks_quality(app, client, member):
    bid, ids = reviewing_build(app, member, n=3)
    url = f"/api/builds/{bid}/examples/{ids[0]}"
    r = client.patch(url, json={"messages": [{"role": "user", "content": "When do you open?"},
                                             {"role": "assistant", "content": "At nine."}]})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["origin"] == "edited" and "too_short" in out["issues"]
    assert out["messages"][1]["content"] == "At nine."

    good = [{"role": "user", "content": "When does the shop open on weekdays?"},
            {"role": "assistant", "content": "Our shop opens at nine in the morning on weekdays."}]
    out = client.patch(url, json={"messages": good}).json()
    assert out["issues"] == []
    # Copying another example makes it a duplicate of it.
    other = client.patch(f"/api/builds/{bid}/examples/{ids[1]}", json={"messages": good}).json()
    assert "duplicate" in other["issues"]

    out = client.patch(url, json={"rating": 1, "is_test": True}).json()
    assert out["rating"] == 1 and out["is_test"] is True and out["origin"] == "edited"
    assert client.patch(url, json={"rating": 2}).status_code == 422

    for bad in ([], [{"role": "user", "content": "only a question"}],
                [{"role": "assistant", "content": "no question"}, {"role": "user", "content": "q"}],
                [{"role": "user", "content": " "}, {"role": "assistant", "content": "answer"}]):
        r = client.patch(url, json={"messages": bad})
        assert r.status_code == 400, bad
        assert "question" in r.json()["detail"].lower() or "message" in r.json()["detail"].lower()
    assert client.patch(f"/api/builds/{bid}/examples/999999", json={"rating": 1}).status_code == 404


def test_delete_is_soft(app, client, member):
    bid, ids = reviewing_build(app, member, n=3)
    assert client.delete(f"/api/builds/{bid}/examples/{ids[0]}").status_code == 204
    assert client.get(f"/api/builds/{bid}/examples").json()["total"] == 2
    db = session(app)
    assert db.get(BuildExample, ids[0]).deleted is True
    db.close()
    assert client.patch(f"/api/builds/{bid}/examples/{ids[0]}", json={"rating": 1}).status_code == 404


def test_others_cannot_review_my_examples(app, client, member):
    bid, ids = reviewing_build(app, member, n=3)
    login(client, "other@example.com")
    assert client.get(f"/api/builds/{bid}/examples").status_code == 404
    assert client.patch(f"/api/builds/{bid}/examples/{ids[0]}", json={"rating": 1}).status_code == 404
    assert client.delete(f"/api/builds/{bid}/examples/{ids[0]}").status_code == 404
    assert client.post(f"/api/builds/{bid}/export").status_code == 404
    # An example id from someone else's build can't be reached through my own build either.
    db = session(app)
    other_id = db.scalar(select(User.id).where(User.email == "other@example.com"))
    db.close()
    mine = build_for(app, other_id, build_id="bld_mine", status="reviewing")
    assert client.patch(f"/api/builds/{mine}/examples/{ids[0]}", json={"rating": 1}).status_code == 404


def test_more_like_this_counts_cost(app, client, member, fake):
    bid, ids = reviewing_build(app, member, n=3)
    r = client.post(f"/api/builds/{bid}/examples/more", json={"example_id": ids[0], "n": 4})
    assert r.status_code == 200, r.text
    made = r.json()
    assert len(made) == 4 and all(e["origin"] == "generated" for e in made)
    req = fake.requests[-1]
    assert "Question number 0" in req["user"].split("<example>", 1)[1]
    assert req["user"].count("<document>") == 1
    db = session(app)
    assert db.get(DatasetBuild, bid).gen_cost_usd > 0
    db.close()
    assert client.get(f"/api/builds/{bid}/examples").json()["total"] == 7

    fake.fail_next(LlmError("rate_limited", "429"))
    r = client.post(f"/api/builds/{bid}/examples/more", json={"example_id": ids[0]})
    assert r.status_code == 503 and r.json()["detail"] == BUILD_ERRORS["llm_rate_limited"]

    db = session(app)
    db.get(User, member).monthly_budget_usd = 0.0
    db.commit()
    db.close()
    r = client.post(f"/api/builds/{bid}/examples/more", json={"example_id": ids[0]})
    assert r.status_code == 400 and r.json()["detail"] == BUILD_ERRORS["over_monthly_budget"]


def test_examples_need_sign_in(app, client, member):
    bid, _ids = reviewing_build(app, member, n=1)
    client.post("/api/auth/logout")
    assert client.get(f"/api/builds/{bid}/examples").status_code == 401
