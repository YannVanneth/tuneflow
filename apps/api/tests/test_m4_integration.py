"""One monthly budget for AI and GPU spend, budget holds while examples are being made, and retrying a failed
build."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from tests.fakes.llm import FakeLlm
from tests.helpers_builds import make_build
from tests.helpers_runs import add_member, login, login_admin, setup_admin
from tuneflow_api.builds.errors import BUILD_ERRORS
from tuneflow_api.llm.demo import demo_examples
from tuneflow_api.models import Dataset, DatasetBuild, LlmSpend, Run, User
from tuneflow_api.routers.build_examples import get_llm_client, get_start_generation, inline_start
from tuneflow_api.runs.budget import available_budget_usd

# --- one monthly budget ----------------------------------------------------------------------------


@pytest.fixture()
def member(app, client):
    setup_admin(client)
    add_member(client, "m@example.com")
    login(client, "m@example.com")
    db = app.state.session_factory()
    uid = db.scalar(select(User.id).where(User.email == "m@example.com"))
    db.close()
    return uid


def _db(app):
    return app.state.session_factory()


def test_ai_spend_counts_toward_the_gpu_budget(app, client, member):
    db = _db(app)
    b = make_build(db, db.get(User, member), status="reviewing")
    b.gen_cost_usd = 15.0
    db.add(LlmSpend(user_id=member, build_id=b.id, usd=15.0))
    db.commit()
    assert available_budget_usd(db, db.get(User, member)) == 5.0
    db.close()
    assert client.get("/api/runs/limits").json()["remaining_budget_usd"] == 5.0


def test_ai_spend_from_last_month_does_not_count(app, client, member):
    db = _db(app)
    b = make_build(db, db.get(User, member), status="reviewing")
    b.gen_cost_usd, b.created_at = 15.0, datetime(2020, 1, 5, tzinfo=UTC)
    db.add(LlmSpend(user_id=member, build_id=b.id, usd=15.0, created_at=datetime(2020, 1, 5, tzinfo=UTC)))
    db.commit()
    db.close()
    assert client.get("/api/runs/limits").json()["remaining_budget_usd"] == 20.0


def test_gpu_spend_counts_toward_the_ai_budget(app, client, member):
    db = _db(app)
    user = db.get(User, member)
    ds = Dataset(id="ds_x", user_id=member, filename="x.jsonl", path="/nowhere", format="chat", n_examples=10,
                 n_tokens=100)
    db.add(ds)
    db.add(Run(id="run_x", user_id=member, name="r", dataset_id="ds_x", model_id="llama-3.2-3b", effort="standard",
               status="ready", cost_cap_usd=16.0, spent_usd=15.0))
    make_build(db, user)
    db.close()
    est = client.get("/api/builds/bld_test/estimate").json()
    assert est["remaining_budget_usd"] == 5.0


# --- two builds at once ----------------------------------------------------------------------------


@pytest.fixture()
def held(app):
    """The AI is FakeLlm and generation never starts, so a build stays 'generating' and keeps its hold."""
    llm = FakeLlm(lambda schema, system, user: demo_examples(system, user))

    async def no_start(build_id, plan):
        return None

    app.dependency_overrides[get_llm_client] = lambda: llm
    app.dependency_overrides[get_start_generation] = lambda: no_start
    yield llm
    app.dependency_overrides.clear()


def test_two_builds_cannot_spend_the_same_budget(app, client, member, held):
    db = _db(app)
    user = db.get(User, member)
    make_build(db, user, build_id="bld_a")
    make_build(db, user, build_id="bld_b")
    db.close()
    # A pricey model, so the amounts are well above a cent.
    login_admin(client)
    assert client.put("/api/settings/llm", json={"provider": "openai_compatible", "base_url": "http://llm.local/v1",
                                                 "api_key": "k", "model": "big", "input_usd_per_mtok": 100.0,
                                                 "output_usd_per_mtok": 300.0}).status_code == 200
    login(client, "m@example.com")
    high = client.get("/api/builds/bld_a/estimate").json()["usd_high"]
    assert high > 1
    # Enough for either one, not for both.
    db = _db(app)
    db.get(User, member).monthly_budget_usd = round(high * 1.5, 2)
    db.commit()
    db.close()
    assert client.get("/api/builds/bld_b/estimate").json()["fits_monthly_budget"] is True
    assert client.post("/api/builds/bld_a/generate", json={}).status_code == 200
    r = client.post("/api/builds/bld_b/generate", json={})
    assert r.status_code == 400 and r.json()["detail"] == BUILD_ERRORS["over_monthly_budget"]
    db = _db(app)
    assert db.get(DatasetBuild, "bld_b").status == "ready"
    # The hold also keeps the money away from GPU runs, and ends when the build stops generating.
    assert available_budget_usd(db, db.get(User, member)) < high
    b = db.get(DatasetBuild, "bld_a")
    b.status, b.gen_cost_usd = "reviewing", 0.0
    db.commit()
    assert available_budget_usd(db, db.get(User, member)) == pytest.approx(round(high * 1.5, 2), abs=0.01)
    db.close()
    assert client.post("/api/builds/bld_b/generate", json={}).status_code == 200


# --- retry after a failure -------------------------------------------------------------------------


def test_failed_build_can_be_priced_and_started_again(app, client, member):
    db = _db(app)
    b = make_build(db, db.get(User, member), status="failed")
    b.error_code = "llm_rate_limited"
    db.commit()
    db.close()
    llm = FakeLlm(lambda schema, system, user: demo_examples(system, user))
    app.dependency_overrides[get_llm_client] = lambda: llm
    app.dependency_overrides[get_start_generation] = inline_start
    try:
        assert client.get("/api/builds/bld_test/estimate").status_code == 200
        r = client.post("/api/builds/bld_test/generate", json={})
        assert r.status_code == 200, r.text
        assert client.get("/api/builds/bld_test").json()["status"] == "reviewing"
    finally:
        app.dependency_overrides.clear()
    login_admin(client)
