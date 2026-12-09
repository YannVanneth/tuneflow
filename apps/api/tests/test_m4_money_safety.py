"""Review fixes for making examples: AI spend can't be lost, repeated or left held (findings C1, C2, I3-I8)."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from tests.fakes.llm import FakeLlm
from tests.helpers_builds import add_examples, make_build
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



# --- C1: a cancelled or stuck generation must end, keep its spend and free its hold --------------------


def ready_to_generate(app, uid, build_id="bld_test", target=30, **kw):
    """Price the build, hold its cap and mark it generating, as POST /generate does."""
    from tuneflow_api.builds.estimate import make_estimate
    from tuneflow_api.runs.budget import hold_for_build
    from tuneflow_api.settings_service import SettingsService

    db = session(app)
    b = make_build(db, db.get(User, uid), build_id=build_id, **kw)
    _, plan = make_estimate(db, b, db.get(User, uid), SettingsService(db, app.state.keys), target)
    hold_for_build(db, b, plan.cap_usd)
    b.status, b.progress = "generating", 0.0
    db.commit()
    db.close()
    return plan


class HangsFrom(FakeLlm):
    """Answers at once until call `n`, then that call and every later one hang until cancelled."""

    def __init__(self, n: int):
        super().__init__(demo_responder)
        self.n = n
        self.calls = 0
        self.hanging = asyncio.Event()

    async def generate_json(self, *, system, user, schema, max_tokens=8000):
        self.calls += 1
        if self.calls >= self.n:
            self.hanging.set()
            await asyncio.sleep(3600)
        return await super().generate_json(system=system, user=user, schema=schema, max_tokens=max_tokens)


def cancel_midway(app, build_id, llm, plan):
    from tuneflow_api.builds import generate

    async def go():
        task = asyncio.create_task(generate.run_build(app.state.session_factory, build_id, llm, plan))
        await llm.hanging.wait()
        task.cancel()  # what arq does when the job times out or the worker shuts down
        await task

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(go())


def ledger(app, build_id) -> float:
    db = session(app)
    try:
        return sum(db.scalars(select(LlmSpend.usd).where(LlmSpend.build_id == build_id)))
    finally:
        db.close()


def test_c1_generation_job_has_a_long_timeout(app):
    from tuneflow_api import worker

    jobs = {getattr(f, "name", getattr(f, "__name__", None)): f for f in worker.WorkerSettings.functions}
    gen = jobs["generate_build"]
    assert gen.timeout_s is not None and gen.timeout_s >= 3 * 3600


def test_c1_cancelled_generation_fails_plainly_and_frees_its_hold(app, client, member):
    plan = ready_to_generate(app, member, n_sources=2, chunks_per_source=3)
    llm = HangsFrom(2)  # one piece (5 examples) is made, then the job is cancelled
    cancel_midway(app, "bld_test", llm, plan)
    db = session(app)
    b = db.get(DatasetBuild, "bld_test")
    assert b.status == "failed" and b.error_code == "gen_interrupted"
    assert b.gen_cost_usd > 0 and ledger(app, "bld_test") == pytest.approx(b.gen_cost_usd)
    assert db.get(BuildBudgetHold, "bld_test") is None
    db.close()


def test_c1_cancelled_generation_with_enough_examples_goes_to_review(app, client, member):
    plan = ready_to_generate(app, member, n_sources=2, chunks_per_source=3)
    cancel_midway(app, "bld_test", HangsFrom(4), plan)  # three pieces: 15 examples
    db = session(app)
    b = db.get(DatasetBuild, "bld_test")
    assert b.status == "reviewing" and b.error_code is None and "stopped" in (b.error_detail or "")
    assert db.get(BuildBudgetHold, "bld_test") is None
    from tuneflow_api.models import BuildExample

    assert db.scalar(select(func.count()).where(BuildExample.build_id == "bld_test", BuildExample.is_test)) >= 1
    db.close()


def test_c1_stuck_generation_is_ended_by_the_worker_cron(app, client, member):
    from tuneflow_api import worker

    ready_to_generate(app, member, build_id="bld_stuck")
    ready_to_generate(app, member, build_id="bld_stuck_many")
    ready_to_generate(app, member, build_id="bld_busy")
    db = session(app)
    add_examples(db, "bld_stuck_many", 12)
    long_ago = datetime.now(UTC) - timedelta(minutes=worker.STUCK_BUILD_MINUTES + 5)
    for bid in ("bld_stuck", "bld_stuck_many"):
        db.get(DatasetBuild, bid).updated_at = long_ago
    db.commit()
    db.close()

    asyncio.run(worker.end_stuck_builds({"session_factory": app.state.session_factory, "keys": app.state.keys}))

    db = session(app)
    stuck, many, busy = (db.get(DatasetBuild, i) for i in ("bld_stuck", "bld_stuck_many", "bld_busy"))
    assert stuck.status == "failed" and stuck.error_code == "gen_interrupted"
    assert many.status == "reviewing"
    assert busy.status == "generating"
    assert db.get(BuildBudgetHold, "bld_stuck") is None and db.get(BuildBudgetHold, "bld_stuck_many") is None
    assert db.get(BuildBudgetHold, "bld_busy") is not None
    db.close()
    crons = {c.coroutine.__name__ for c in worker.WorkerSettings.cron_jobs}
    assert "end_stuck_builds" in crons


def test_c1_holds_count_only_while_generating_and_only_what_is_left(app, client, member):
    from tuneflow_api.runs.budget import reserved_usd

    db = session(app)
    user = db.get(User, member)
    b = make_build(db, user, build_id="bld_gen", status="generating")
    b.gen_cost_usd = 5.0  # paid last month by an earlier try; not part of this try's hold
    db.add(LlmSpend(user_id=member, build_id="bld_gen", usd=5.0,
                    created_at=datetime.now(UTC) - timedelta(days=40)))
    db.add(BuildBudgetHold(build_id="bld_gen", user_id=member, usd=2.0))
    make_build(db, user, build_id="bld_done", status="failed")
    db.add(BuildBudgetHold(build_id="bld_done", user_id=member, usd=7.0))
    db.commit()
    assert reserved_usd(db, member) == pytest.approx(2.0)
    db.add(LlmSpend(user_id=member, build_id="bld_gen", usd=0.5))  # this try has spent 0.50 so far
    db.commit()
    assert reserved_usd(db, member) == pytest.approx(1.5)
    db.close()


# --- I3: a re-run must not pay twice or go past the cap -------------------------------------------------


class FixedCost(FakeLlm):
    """Every call costs the same known amount."""

    def __init__(self, usd: float):
        super().__init__(demo_responder)
        self.usd = usd

    async def generate_json(self, *, system, user, schema, max_tokens=8000):
        from tuneflow_api.llm.types import LlmResult

        r = await super().generate_json(system=system, user=user, schema=schema, max_tokens=max_tokens)
        return LlmResult(r.parsed, r.input_tokens, r.output_tokens, self.usd)


def test_i3_generation_job_runs_only_once(app):
    from tuneflow_api import worker

    jobs = {getattr(f, "name", None): f for f in worker.WorkerSettings.functions}
    assert jobs["generate_build"].max_tries == 1


def test_i3_a_rerun_skips_pieces_already_made_and_counts_what_was_spent(app, client, member):
    from tuneflow_api.builds import generate
    from tuneflow_api.models import BuildExample

    plan = ready_to_generate(app, member, n_sources=2, chunks_per_source=3)
    plan.cap_usd = 0.05
    plan.call_high_usd = dict.fromkeys(plan.chunk_ids, 0.01)
    # A first run made the first two pieces' examples and paid 0.02, then the worker died without a trace.
    db = session(app)
    for cid in plan.chunk_ids[:2]:
        add_examples(db, "bld_test", 5, chunk_id=cid)
    db.add_all([LlmSpend(user_id=member, build_id="bld_test", usd=0.01) for _ in range(2)])
    db.commit()
    db.close()

    llm = FixedCost(0.008)
    asyncio.run(generate.run_build(app.state.session_factory, "bld_test", llm, plan))
    # 0.02 already spent: 3 more calls fit under the 0.05 cap (0.02 + 3 x 0.008 + 0.01 > 0.05 stops the 4th).
    assert len(llm.requests) == 3
    db = session(app)
    rows = db.scalars(select(BuildExample).where(BuildExample.build_id == "bld_test")).all()
    assert {r.chunk_id for r in rows[10:]}.isdisjoint(plan.chunk_ids[:2])
    assert len(rows) == 25
    assert ledger(app, "bld_test") == pytest.approx(0.044) and ledger(app, "bld_test") <= plan.cap_usd
    db.close()


# --- I4: build uploads are cut off at the size limit, whatever the request says ---------------------------


def multipart(size: int) -> tuple[bytes, str]:
    boundary = "tfboundary"
    head = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"files\"; filename=\"big.txt\"\r\n"
            "Content-Type: text/plain\r\n\r\n").encode()
    return head + b"a" * size + f"\r\n--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"


def test_i4_build_upload_with_too_big_content_length_is_refused(app, client, member):
    from tuneflow_api.builds.errors import BUILD_ERRORS
    from tuneflow_api.builds.schemas import MAX_SOURCE_BYTES

    bid = build_for(app, member, status="draft", n_sources=0)
    body, ctype = multipart(10)
    r = client.post(f"/api/builds/{bid}/sources", content=body,
                    headers={"content-type": ctype, "content-length": str(MAX_SOURCE_BYTES * 2)})
    assert r.status_code == 413 and r.json()["detail"] == BUILD_ERRORS["file_too_big"]


def test_i4_build_upload_sent_in_chunks_is_cut_off_at_the_limit(app, client, member, monkeypatch):
    from tuneflow_api.builds.errors import BUILD_ERRORS

    monkeypatch.setattr(builds_router, "MAX_BYTES", 2000)
    bid = build_for(app, member, status="draft", n_sources=0)
    body, ctype = multipart(200_000)  # over the 2000 byte limit + the multipart slack

    def chunks():  # no Content-Length: the body arrives in pieces
        for i in range(0, len(body), 1000):
            yield body[i:i + 1000]

    r = client.post(f"/api/builds/{bid}/sources", content=chunks(), headers={"content-type": ctype})
    assert r.status_code == 413 and r.json()["detail"] == BUILD_ERRORS["file_too_big"]

    small, ctype = multipart(100)
    r = client.post(f"/api/builds/{bid}/sources", content=iter([small]), headers={"content-type": ctype})
    assert r.status_code == 201, r.text


# --- I5: an AI model with no known price must not spend without limit -----------------------------------


def unpriced_model(client):
    from tests.helpers_runs import login_admin

    login_admin(client)
    r = client.put("/api/settings/llm", json={"provider": "openai_compatible", "base_url": "https://ai.example.com/v1",
                                              "api_key": "k-x", "model": "mystery-model"})
    assert r.status_code == 200, r.text
    login(client, "m@example.com")


def test_i5_unknown_price_is_said_plainly_and_nothing_is_made(app, client, member, fake):
    from tuneflow_api.builds.errors import BUILD_ERRORS
    from tuneflow_api.builds.estimate import EXPLAIN

    bid = build_for(app, member)
    unpriced_model(client)
    est = client.get(f"/api/builds/{bid}/estimate").json()
    assert EXPLAIN["no_price"].format(model="mystery-model") in est["explanations"]
    r = client.post(f"/api/builds/{bid}/generate", json={})
    assert r.status_code == 400 and r.json()["detail"] == BUILD_ERRORS["price_unknown"]
    assert fake.requests == []
    db = session(app)
    assert db.get(DatasetBuild, bid).status == "ready" and db.get(BuildBudgetHold, bid) is None
    db.close()


def test_i5_more_like_this_refuses_with_an_unknown_price(app, client, member, fake):
    from tuneflow_api.builds.errors import BUILD_ERRORS

    bid = build_for(app, member, status="reviewing")
    db = session(app)
    ex = add_examples(db, bid, 12)[0].id
    db.close()
    unpriced_model(client)
    r = client.post(f"/api/builds/{bid}/examples/more", json={"example_id": ex})
    assert r.status_code == 400 and r.json()["detail"] == BUILD_ERRORS["price_unknown"]
    assert fake.requests == []


# --- I6: "at most" is the real cap, and one call can't cost more than it reserved -------------------------


def estimate_and_plan(app, uid, target=30):
    from tuneflow_api.builds.estimate import make_estimate
    from tuneflow_api.settings_service import SettingsService

    db = session(app)
    b = db.get(DatasetBuild, "bld_test") or make_build(db, db.get(User, uid), n_sources=2, chunks_per_source=3)
    try:
        return make_estimate(db, b, db.get(User, uid), SettingsService(db, app.state.keys), target)
    finally:
        db.close()


def test_i6_the_most_shown_is_the_cap_generation_keeps(app, client, member):
    from tuneflow_api.builds.estimate import EXPLAIN

    est, plan = estimate_and_plan(app, member)
    assert est.fits_monthly_budget
    assert plan.cap_usd == pytest.approx(est.usd_high)
    assert plan.cap_usd >= sum(plan.call_high_usd.values()) - 1e-12  # the planned calls all fit
    assert EXPLAIN["priced"].format(model=est.model, usd=f"{est.usd_high:.2f}") in est.explanations
    assert round(est.usd_high, 2) == est.usd_high  # whole cents: the web shows the same number


def test_i6_each_call_reserves_its_longest_possible_answer(app, client, member):
    from tuneflow_api.builds.estimate import call_usd
    from tuneflow_api.llm.prices import price_for

    _, plan = estimate_and_plan(app, member)
    longest_answer = call_usd(price_for("claude-haiku-5-5"), 0, plan.max_tokens)
    assert all(high >= longest_answer for high in plan.call_high_usd.values())


def test_i6_more_like_this_reserves_its_longest_possible_answer(app, client, member, fake):
    from tests.helpers_runs import login_admin
    from tuneflow_api.builds.errors import BUILD_ERRORS

    login_admin(client)
    client.put("/api/settings/llm", json={"provider": "anthropic", "api_key": "sk-ant-x", "model": "claude-haiku-5-5",
                                         "input_usd_per_mtok": 1.0, "output_usd_per_mtok": 1000.0})
    login(client, "m@example.com")
    bid = build_for(app, member, status="reviewing")
    db = session(app)
    ex = add_examples(db, bid, 12)[0].id
    db.get(User, member).monthly_budget_usd = 3.0  # less than 1 example's longest answer (4900 tokens = $4.90)
    db.commit()
    db.close()
    r = client.post(f"/api/builds/{bid}/examples/more", json={"example_id": ex, "n": 1})
    assert r.status_code == 400 and r.json()["detail"] == BUILD_ERRORS["over_monthly_budget"]
    assert fake.requests == []


# --- I8: each way the AI provider fails gets its own plain sentence ---------------------------------------


class FailsWith(FakeLlm):
    def __init__(self, err):
        super().__init__(demo_responder)
        self.err = err

    async def generate_json(self, *, system, user, schema, max_tokens=8000):
        self.requests.append({"user": user})
        raise self.err


@pytest.mark.parametrize(("code", "expected"), [("bad_request", "llm_bad_model"), ("unavailable", "llm_unreachable")])
def test_i8_provider_errors_get_their_own_plain_sentence(app, client, member, code, expected):
    from tuneflow_api.builds import generate
    from tuneflow_api.builds.errors import BUILD_ERRORS
    from tuneflow_api.llm.types import LlmError

    plan = ready_to_generate(app, member)
    asyncio.run(generate.run_build(app.state.session_factory, "bld_test", FailsWith(LlmError(code, "x")), plan))
    db = session(app)
    b = db.get(DatasetBuild, "bld_test")
    assert b.status == "failed" and b.error_code == expected
    db.close()
    assert "Try again; nothing more will be charged" not in BUILD_ERRORS[expected]


@pytest.mark.parametrize(("code", "status", "expected"),
                         [("bad_request", 400, "llm_bad_model"), ("unavailable", 503, "llm_unreachable")])
def test_i8_more_like_this_says_which_provider_error(app, client, member, fake, code, status, expected):
    from tuneflow_api.builds.errors import BUILD_ERRORS
    from tuneflow_api.llm.types import LlmError

    bid = build_for(app, member, status="reviewing")
    db = session(app)
    ex = add_examples(db, bid, 12)[0].id
    db.close()
    fake.fail_next(LlmError(code, "x"))
    r = client.post(f"/api/builds/{bid}/examples/more", json={"example_id": ex})
    assert r.status_code == status and r.json()["detail"] == BUILD_ERRORS[expected]


def test_i8_stopping_at_its_own_price_cap_is_not_called_over_budget(app, client, member):
    from tuneflow_api.builds import generate

    plan = ready_to_generate(app, member)
    plan.cap_usd = 0.0000001  # its own cap, with plenty of monthly budget left
    llm = FakeLlm(demo_responder)
    asyncio.run(generate.run_build(app.state.session_factory, "bld_test", llm, plan))
    db = session(app)
    b = db.get(DatasetBuild, "bld_test")
    assert llm.requests == [] and b.status == "failed" and b.error_code == "price_cap_reached"
    db.close()
