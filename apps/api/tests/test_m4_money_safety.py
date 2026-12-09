"""Review fixes for making examples: AI spend can't be lost, repeated or left held (findings C1, C2, I3-I8)."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from tests.fakes.llm import FakeLlm
from tests.helpers_builds import make_build
from tests.helpers_runs import add_member, login, setup_admin
from tuneflow_api.llm.demo import demo_examples
from tuneflow_api.models import BuildBudgetHold, DatasetBuild, LlmSpend, User
from tuneflow_api.routers import builds as builds_router
from tuneflow_api.routers.build_examples import get_llm_client, get_start_generation, inline_start
from tuneflow_api.runs.budget import available_budget_usd, llm_spent_this_month


def demo_responder(schema, system, user):
    return demo_examples(system, user)


@pytest.fixture()
def member(app, client):
    setup_admin(client)
    add_member(client, "m@example.com")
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


def spent(app, uid) -> float:
    db = session(app)
    try:
        return llm_spent_this_month(db, uid)
    finally:
        db.close()


# --- C2: deleting a build must not give its AI spend back ------------------------------------------------


def test_c2_deleting_a_build_keeps_its_ai_spend_counted(app, client, member, fake):
    bid = build_for(app, member)
    assert client.post(f"/api/builds/{bid}/generate", json={}).status_code == 200
    db = session(app)
    ids = [e for e in db.scalars(select(DatasetBuild.id))]
    first = db.scalar(select(LlmSpend.id))
    db.close()
    assert ids == [bid] and first is not None
    before = spent(app, member)
    assert before > 0

    # "More like this" spend is in the same ledger.
    db = session(app)
    from tuneflow_api.models import BuildExample

    ex = db.scalar(select(BuildExample.id).where(BuildExample.build_id == bid))
    db.close()
    assert client.post(f"/api/builds/{bid}/examples/more", json={"example_id": ex, "n": 2}).status_code == 200
    after_more = spent(app, member)
    assert after_more > before

    assert client.delete(f"/api/builds/{bid}").status_code == 204
    assert spent(app, member) == pytest.approx(after_more)


def test_c2_ai_spend_counts_in_the_month_it_was_spent(app, client, member):
    db = session(app)
    now = datetime.now(UTC)
    last_month = now.replace(day=1) - timedelta(days=3)
    old = make_build(db, db.get(User, member), build_id="bld_old")
    old.created_at = last_month  # made last month, but its examples were paid for this month
    db.add_all([LlmSpend(user_id=member, build_id="bld_old", usd=0.40, created_at=now),
                LlmSpend(user_id=member, build_id="bld_old", usd=5.00, created_at=last_month)])
    db.commit()
    db.close()
    assert spent(app, member) == pytest.approx(0.40)


def test_c2_deleting_a_build_removes_its_budget_hold(app, client, member):
    bid = build_for(app, member, status="failed")
    db = session(app)
    db.add(BuildBudgetHold(build_id=bid, user_id=member, usd=3.0))
    db.commit()
    db.close()
    assert client.delete(f"/api/builds/{bid}").status_code == 204
    db = session(app)
    assert db.get(BuildBudgetHold, bid) is None
    db.close()


def test_c2_deleting_a_build_while_making_examples_is_refused_plainly(app, client, member):
    bid = build_for(app, member, status="generating")
    db = session(app)
    db.add(BuildBudgetHold(build_id=bid, user_id=member, usd=3.0))
    db.commit()
    before = available_budget_usd(db, db.get(User, member))
    db.close()
    r = client.delete(f"/api/builds/{bid}")
    assert r.status_code == 409 and r.json()["detail"] == builds_router.BUSY_DELETE
    db = session(app)
    assert db.get(DatasetBuild, bid) is not None and db.get(BuildBudgetHold, bid) is not None
    assert available_budget_usd(db, db.get(User, member)) == pytest.approx(before)
    db.close()

