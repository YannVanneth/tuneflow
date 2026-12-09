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
