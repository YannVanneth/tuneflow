import pytest

from tests.fakes.vast import FakeVast, make_offer
from tests.test_auth_setup import create_admin
from tuneflow_api.estimator.catalog import MODELS
from tuneflow_api.models import Dataset, User
from tuneflow_api.providers.vast.types import VastError
from tuneflow_api.routers import estimates


@pytest.fixture()
def vast(app):
    fake = FakeVast(offers=[make_offer(1, "RTX 3090", 24, 0.30), make_offer(2, "RTX 4090", 24, 0.40)])
    app.dependency_overrides[estimates.get_vast] = lambda: fake
    yield fake
    app.dependency_overrides.clear()


def add_dataset(app, email: str, ds_id: str = "ds_1") -> str:
    db = app.state.session_factory()
    try:
        user = db.query(User).filter_by(email=email).one()
        db.add(Dataset(id=ds_id, user_id=user.id, filename="faq.jsonl", path="/x", format="chat",
                       n_examples=800, n_tokens=400_000))
        db.commit()
    finally:
        db.close()
    return ds_id


def admin_email(client) -> str:
    return client.get("/api/auth/me").json()["email"]


def test_models_endpoint_lists_catalog(client):
    assert client.get("/api/models").status_code == 401
    create_admin(client)
    r = client.get("/api/models")
    assert r.status_code == 200
    assert [m["id"] for m in r.json()] == [m.id for m in MODELS]
    assert {"label", "hint", "hf_id", "size_b", "min_vram_gb", "license"} <= set(r.json()[0])


def test_estimate_endpoint_plain_400_for_unknown_dataset(client, vast):
    create_admin(client)
    r = client.post("/api/runs/estimate", json={"dataset_id": "ds_nope", "model_id": "qwen-2.5-7b"})
    assert r.status_code == 400
    msg = r.json()["detail"]
    assert isinstance(msg, str) and msg.endswith(".") and "ds_nope" not in msg
    assert vast.calls == []  # nothing asked of Vast for a bad request


def test_estimate_endpoint_plain_400_for_unknown_model(client, vast):
    create_admin(client)
    ds = add_dataset(client.app, admin_email(client))
    r = client.post("/api/runs/estimate", json={"dataset_id": ds, "model_id": "gpt-9"})
    assert r.status_code == 400 and r.json()["detail"].endswith(".")


def test_estimate_endpoint_returns_price(client, vast):
    create_admin(client)
    ds = add_dataset(client.app, admin_email(client))
    r = client.post("/api/runs/estimate", json={"dataset_id": ds, "model_id": "qwen-2.5-7b", "effort": "quick"})
    assert r.status_code == 200, r.text
    est = r.json()
    assert est["gpu_name"] in {"RTX 3090", "RTX 4090"}
    assert est["usd"] > 0 and est["usd_high"] >= est["usd"]
    assert est["fits_run_cap"] is True and est["fits_monthly_budget"] is True
    assert est["explanations"]
    assert vast.calls == ["search_offers"]  # only looked; nothing rented


def test_estimate_refuses_a_spending_limit_of_zero_or_less(client, vast):
    create_admin(client)
    ds = add_dataset(client.app, admin_email(client))
    for cap in (0, -1):
        r = client.post("/api/runs/estimate", json={"dataset_id": ds, "model_id": "auto", "max_spend_usd": cap})
        assert r.status_code == 422, r.text
    assert vast.calls == []


def test_estimate_endpoint_hides_other_peoples_datasets(client, vast):
    create_admin(client)
    ds = add_dataset(client.app, admin_email(client))
    client.post("/api/users", json={"email": "m@example.com", "name": "M", "password": "member pass 1"})
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"email": "m@example.com", "password": "member pass 1"})
    r = client.post("/api/runs/estimate", json={"dataset_id": ds, "model_id": "qwen-2.5-7b"})
    assert r.status_code == 400


def test_estimate_endpoint_plain_400_when_no_gpu_fits(client, vast):
    vast.offers = [make_offer(9, "RTX 3060", 12, 0.08)]
    create_admin(client)
    ds = add_dataset(client.app, admin_email(client))
    r = client.post("/api/runs/estimate", json={"dataset_id": ds, "model_id": "qwen-2.5-14b"})
    assert r.status_code == 400
    assert "No suitable GPU" in r.json()["detail"] or "no machine" in r.json()["detail"].lower()


def test_estimate_endpoint_plain_400_for_bad_vast_key(client, vast):
    vast.fail_next("search_offers", VastError("auth", "Invalid user key"))
    create_admin(client)
    ds = add_dataset(client.app, admin_email(client))
    r = client.post("/api/runs/estimate", json={"dataset_id": ds, "model_id": "qwen-2.5-7b"})
    assert r.status_code == 400
    assert "Vast.ai" in r.json()["detail"] and "Invalid user key" not in r.json()["detail"]


def test_estimate_endpoint_plain_400_when_vast_not_connected(client):
    create_admin(client)
    ds = add_dataset(client.app, admin_email(client))
    r = client.post("/api/runs/estimate", json={"dataset_id": ds, "model_id": "qwen-2.5-7b"})
    assert r.status_code == 400
    assert "Vast.ai" in r.json()["detail"]


@pytest.mark.parametrize(("model_id", "effort"), [("llama-3.2-3b", "standard"), ("qwen-2.5-14b", "thorough")])
def test_rented_run_stores_the_estimate_the_person_saw(client, vast, model_id, effort):
    """The lifecycle prices with the same estimator as POST /api/runs/estimate: same GPU, hours and dollars."""
    import asyncio

    from tuneflow_api.models import Run
    from tuneflow_api.runs import lifecycle
    from tuneflow_api.runs.schemas import Estimate

    vast.offers = [make_offer(1, "RTX 3090", 24, 0.30), make_offer(2, "RTX 4090", 24, 0.40),
                   make_offer(3, "A100 SXM4", 80, 1.20), make_offer(4, "RTX 3060", 12, 0.08)]
    create_admin(client)
    ds = add_dataset(client.app, admin_email(client))
    r = client.post("/api/runs/estimate", json={"dataset_id": ds, "model_id": model_id, "effort": effort})
    assert r.status_code == 200, r.text
    seen = Estimate.model_validate(r.json())

    db = client.app.state.session_factory()
    user = db.query(User).filter_by(email=admin_email(client)).one()
    db.add(Run(id="run_same", user_id=user.id, name="Bot", dataset_id=ds, model_id=model_id, effort=effort,
               status="queued", cost_cap_usd=5.0))
    db.commit()
    asyncio.run(lifecycle.start_run(db, vast, "run_same", public_url="https://tf.example.com", image="img",
                                    hmac_key="k", team_cap_usd=5.0))
    db.expire_all()
    run = db.get(Run, "run_same")
    assert run.status == "booting", run.failure_detail
    assert Estimate.model_validate_json(run.estimate_json) == seen
    assert (run.gpu_name, run.dph_usd) == (seen.gpu_name, seen.dph_usd)
    db.close()


def test_lifecycle_rents_nothing_whose_worst_case_is_over_the_cap(client, vast):
    """The usd_high check before renting is the estimator's: an offer the estimate would flag is never rented."""
    import asyncio

    from tuneflow_api.estimator import expected_hours, training_plan
    from tuneflow_api.estimator.catalog import get_model
    from tuneflow_api.estimator.estimate import usd_high
    from tuneflow_api.models import Run
    from tuneflow_api.runs import lifecycle

    create_admin(client)
    ds = add_dataset(client.app, admin_email(client))
    model = get_model("qwen-2.5-7b")
    offer = make_offer(9, "RTX 4090", 24, 0.40)
    vast.offers = [offer]
    plan = training_plan(model, 800, 400_000, "standard")
    high = usd_high(offer.dph_usd * expected_hours(offer, model, 400_000, plan.epochs), offer.dph_usd)
    db = client.app.state.session_factory()
    user = db.query(User).filter_by(email=admin_email(client)).one()
    for rid, cap in (("run_low", round(high - 0.02, 2)), ("run_ok", round(high + 0.02, 2))):
        db.add(Run(id=rid, user_id=user.id, name="Bot", dataset_id=ds, model_id="qwen-2.5-7b", effort="standard",
                   status="queued", cost_cap_usd=cap))
        db.commit()
        asyncio.run(lifecycle.start_run(db, vast, rid, public_url="https://tf.example.com", image="img",
                                        hmac_key="k", team_cap_usd=5.0))
    db.expire_all()
    assert db.get(Run, "run_low").failure_code == "no_gpu_available"
    assert db.get(Run, "run_ok").status == "booting"
    assert len(vast.created) == 1
    db.close()
