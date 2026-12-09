"""Tests for interruptible (bid) GPU offers, ranking with restart overhead, and savings estimation."""

import asyncio
import json

import httpx
import pytest
import respx

from tests.fakes.vast import FakeVast, make_offer
from tuneflow_api.autopilot import AdvancedSettings
from tuneflow_api.estimator import (
    INTERRUPTIBLE_RESTART_OVERHEAD,
    expected_hours,
    expected_usd,
    rank_offers,
)
from tuneflow_api.estimator.catalog import get_model
from tuneflow_api.estimator.estimate import estimate_run
from tuneflow_api.models import Dataset, User
from tuneflow_api.providers.vast.client import VastHttpClient
from tuneflow_api.providers.vast.types import OfferQuery


def test_advanced_settings_allow_interruptible_defaults_false():
    assert AdvancedSettings().allow_interruptible is False
    assert AdvancedSettings(allow_interruptible=True).allow_interruptible is True


def test_rank_offers_applies_restart_overhead_to_interruptible():
    model = get_model("llama-3.2-3b")
    assert model is not None
    # Same GPU: on-demand is $0.40/hr.
    ondemand = make_offer(1, "RTX 4090", 24, dph_usd=0.40, interruptible=False)
    # Slightly cheaper interruptible ($0.38/hr): after overhead (> 1.0), it is MORE expensive than on-demand.
    barely_cheaper = make_offer(2, "RTX 4090", 24, dph_usd=0.38, interruptible=True)
    # Much cheaper interruptible ($0.20/hr): even with overhead, it beats on-demand.
    much_cheaper = make_offer(3, "RTX 4090", 24, dph_usd=0.20, interruptible=True)

    assert INTERRUPTIBLE_RESTART_OVERHEAD > 1.0
    base_h = expected_hours(ondemand, model, 200_000, 3.0)
    int_h = expected_hours(much_cheaper, model, 200_000, 3.0)
    assert int_h == pytest.approx(base_h * INTERRUPTIBLE_RESTART_OVERHEAD)

    base_usd = expected_usd(ondemand, model, 200_000, 3.0)
    barely_usd = expected_usd(barely_cheaper, model, 200_000, 3.0)
    much_usd = expected_usd(much_cheaper, model, 200_000, 3.0)
    assert barely_usd > base_usd
    assert much_usd < base_usd

    ranked = rank_offers([ondemand, barely_cheaper, much_cheaper], model, 200_000, "standard", epochs=3.0)
    assert [o.id for o in ranked] == [3, 1, 2]


def test_estimate_run_reports_dollar_savings_for_interruptible(db):
    user = User(email="sav@x.io", name="Sav", password_hash="x", role="member", monthly_budget_usd=20.0)
    db.add(user)
    db.commit()
    ds = Dataset(id="ds_sav", user_id=user.id, filename="a.jsonl", path="/tmp/a.jsonl",
                 format="chat", n_examples=500, n_tokens=250_000)
    db.add(ds)
    db.commit()
    model = get_model("llama-3.2-3b")
    ondemand = make_offer(1, "RTX 4090", 24, dph_usd=0.60, interruptible=False)
    bid = make_offer(2, "RTX 4090", 24, dph_usd=0.20, interruptible=True)

    est = estimate_run(db, user, ds, model, "standard", [ondemand, bid], run_cap_usd=5.0)
    assert est.interruptible is True
    assert est.savings_usd is not None and est.savings_usd > 0
    ondemand_est = estimate_run(db, user, ds, model, "standard", [ondemand], run_cap_usd=5.0)
    assert est.savings_usd == pytest.approx(round(ondemand_est.usd - est.usd, 2))
    assert any("$" in line and "save" in line.lower() for line in est.explanations)

    assert ondemand_est.interruptible is False
    assert ondemand_est.savings_usd is None


def test_fake_vast_excludes_interruptible_unless_requested():
    async def go():
        vast = FakeVast(offers=[
            make_offer(1, dph_usd=0.40, interruptible=False),
            make_offer(2, dph_usd=0.18, interruptible=True),
        ])
        only_od = await vast.search_offers(OfferQuery(min_gpu_ram_gb=16, max_dph_usd=1.0))
        assert [o.id for o in only_od] == [1]

        both = await vast.search_offers(
            OfferQuery(min_gpu_ram_gb=16, max_dph_usd=1.0, include_interruptible=True)
        )
        assert [o.id for o in both] == [1, 2]

    asyncio.run(go())


@respx.mock
def test_vast_http_client_searches_bid_offers_and_sends_bid_price():
    seen_types: list[str] = []

    def handle_bundles(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen_types.append(body["type"])
        if body["type"] == "ondemand":
            return httpx.Response(200, json={"offers": [
                {"id": 10, "gpu_name": "RTX 4090", "num_gpus": 1, "gpu_ram": 24576,
                 "dph_total": 0.45, "reliability": 0.99, "inet_down": 500, "cuda_max_good": 12.4, "disk_space": 120},
            ]})
        return httpx.Response(200, json={"offers": [
            {"id": 20, "gpu_name": "RTX 4090", "num_gpus": 1, "gpu_ram": 24576,
             "dph_total": 0.18, "min_bid": 0.16, "reliability": 0.99, "inet_down": 500, "cuda_max_good": 12.4,
             "disk_space": 120},
        ]})

    respx.post("https://console.vast.ai/api/v0/bundles/").mock(side_effect=handle_bundles)
    create_route = respx.put("https://console.vast.ai/api/v0/asks/20/").mock(
        return_value=httpx.Response(200, json={"success": True, "new_contract": 777})
    )

    async def go():
        client = VastHttpClient("secret-key")
        offers = await client.search_offers(
            OfferQuery(min_gpu_ram_gb=16, max_dph_usd=1.0, include_interruptible=True)
        )
        assert seen_types == ["ondemand", "bid"]
        by_id = {o.id: o for o in offers}
        assert by_id[10].interruptible is False
        assert by_id[20].interruptible is True

        cid = await client.create_instance(
            20, image="img", env={}, disk_gb=60, label="tuneflow-run_1", onstart="echo hi", bid_price_usd=0.18
        )
        assert cid == 777
        sent = json.loads(create_route.calls[0].request.content)
        assert sent["price"] == 0.18

    asyncio.run(go())
