"""VastHttpClient against a mocked Vast.ai REST API (respx). No real calls, no real GPUs."""

import asyncio
import json

import httpx
import pytest
import respx

from tuneflow_api.providers.vast.client import VastHttpClient
from tuneflow_api.providers.vast.types import OfferQuery, VastError

BASE = "https://console.vast.ai/api/v0"
V1 = "https://console.vast.ai/api/v1"
KEY = "sk-vast-secret-123456"


def run(coro):
    return asyncio.run(coro)


def raw_offer(**kw) -> dict:
    o = {
        "id": 111,
        "ask_contract_id": 111,
        "gpu_name": "RTX 4090",
        "num_gpus": 1,
        "gpu_ram": 24564,  # MB
        "dph_total": 0.412,
        "reliability": 0.997,
        "reliability2": 0.996,
        "inet_down": 812.5,
        "cuda_max_good": 12.4,
        "disk_space": 120.0,
        "dlperf": 71.3,
        "rentable": True,
    }
    o.update(kw)
    return o


def raw_instance(**kw) -> dict:
    i = {"id": 4242, "label": "tuneflow-run_abc", "actual_status": "running", "dph_total": 0.41}
    i.update(kw)
    return i


@respx.mock
def test_vast_search_sends_filters_and_parses_offers():
    route = respx.post(f"{BASE}/bundles/").mock(
        return_value=httpx.Response(200, json={"offers": [raw_offer(), raw_offer(id=222, dlperf=None)]})
    )
    q = OfferQuery(min_gpu_ram_gb=16, max_dph_usd=1.5, min_disk_gb=60)
    offers = run(VastHttpClient(KEY).search_offers(q))

    req = route.calls.last.request
    assert req.headers["authorization"] == f"Bearer {KEY}"
    assert KEY not in str(req.url)
    body = json.loads(req.content)
    assert body["gpu_ram"] == {"gte": 16 * 1024}  # Vast filters GPU memory in MB
    assert body["dph_total"] == {"lte": 1.5}
    assert body["reliability"] == {"gte": 0.98}
    assert body["inet_down"] == {"gte": 200}
    assert body["cuda_max_good"] == {"gte": 12.1}
    assert body["disk_space"] == {"gte": 60}
    assert body["num_gpus"] == {"eq": 1}
    assert body["rentable"] == {"eq": True} and body["rented"] == {"eq": False}
    assert body["verified"] == {"eq": True}
    assert body["type"] == "ondemand"
    assert body["allocated_storage"] == 60  # so dph_total includes the disk we will rent

    assert [o.id for o in offers] == [111, 222]
    o = offers[0]
    assert o.gpu_name == "RTX 4090" and o.num_gpus == 1
    assert o.gpu_ram_gb == pytest.approx(24564 / 1024)
    assert o.dph_usd == pytest.approx(0.412)
    assert o.reliability == pytest.approx(0.997)
    assert o.inet_down_mbps == pytest.approx(812.5)
    assert o.cuda == pytest.approx(12.4)
    assert o.disk_gb == pytest.approx(120.0)
    assert o.dlperf == pytest.approx(71.3)
    assert offers[1].dlperf is None


@respx.mock
def test_vast_search_skips_malformed_offers():
    respx.post(f"{BASE}/bundles/").mock(
        return_value=httpx.Response(200, json={"offers": [raw_offer(), {"id": 9, "gpu_name": None}]})
    )
    offers = run(VastHttpClient(KEY).search_offers(OfferQuery(min_gpu_ram_gb=16, max_dph_usd=1)))
    assert [o.id for o in offers] == [111]


@pytest.mark.parametrize(
    "status,body",
    [
        (401, {"success": False, "error": "auth_error", "msg": "Invalid user key"}),
        (403, {"success": False, "error": "forbidden", "msg": "no"}),
        (404, {"success": False, "error": "auth_error", "msg": "Invalid user key"}),
    ],
)
@respx.mock
def test_vast_auth_error_maps_to_auth(status, body):
    respx.post(f"{BASE}/bundles/").mock(return_value=httpx.Response(status, json=body))
    respx.get(f"{BASE}/users/current/").mock(return_value=httpx.Response(status, json=body))
    client = VastHttpClient(KEY)
    with pytest.raises(VastError) as e:
        run(client.search_offers(OfferQuery(min_gpu_ram_gb=16, max_dph_usd=1)))
    assert e.value.code == "auth"
    with pytest.raises(VastError) as e:
        run(client.balance_usd())
    assert e.value.code == "auth"


@respx.mock
def test_vast_create_sends_ask_and_returns_contract_id():
    route = respx.put(f"{BASE}/asks/111/").mock(
        return_value=httpx.Response(200, json={"success": True, "new_contract": 7654321})
    )
    iid = run(
        VastHttpClient(KEY).create_instance(
            111, image="ghcr.io/tuneflow/runner:latest", env={"TF_RUN": "run_abc"}, disk_gb=60,
            label="tuneflow-run_abc", onstart="tuneflow-runner",
        )
    )
    assert iid == 7654321
    body = json.loads(route.calls.last.request.content)
    assert body["image"] == "ghcr.io/tuneflow/runner:latest"
    assert body["env"] == {"TF_RUN": "run_abc"}
    assert body["disk"] == 60
    assert body["label"] == "tuneflow-run_abc"
    assert body["onstart"] == "tuneflow-runner"
    assert body["cancel_unavail"] is True


@pytest.mark.parametrize(
    "status,body",
    [
        (404, {"success": False, "error": "invalid_args", "msg": "error 404/3603: no_such_ask Instance type by id 111 is not available."}),
        (410, {"success": False, "error": "no_such_ask", "msg": "gone"}),
        (400, {"success": False, "error": "no_such_ask", "msg": "taken"}),
    ],
)
@respx.mock
def test_vast_create_offer_taken_maps_to_offer_gone(status, body):
    respx.put(f"{BASE}/asks/111/").mock(return_value=httpx.Response(status, json=body))
    with pytest.raises(VastError) as e:
        run(VastHttpClient(KEY).create_instance(111, image="i", env={}, disk_gb=60, label="l", onstart=""))
    assert e.value.code == "offer_gone"


@pytest.mark.parametrize(
    "status,body",
    [
        (402, {"success": False, "error": "insufficient_credit", "msg": "Not enough credit"}),
        (400, {"success": False, "error": "invalid_args", "msg": "Your account lacks credit; add funds to continue."}),
        (400, {"success": False, "error": "insufficient_funds", "msg": "balance too low"}),
    ],
)
@respx.mock
def test_vast_create_without_credit_maps_to_insufficient_credit(status, body):
    respx.put(f"{BASE}/asks/111/").mock(return_value=httpx.Response(status, json=body))
    with pytest.raises(VastError) as e:
        run(VastHttpClient(KEY).create_instance(111, image="i", env={}, disk_gb=60, label="l", onstart=""))
    assert e.value.code == "insufficient_credit"


@pytest.mark.parametrize("status", [429, 500, 503])
@respx.mock
def test_vast_busy_or_down_maps_to_unavailable(status):
    respx.get(f"{BASE}/users/current/").mock(return_value=httpx.Response(status, text="API requests too frequent"))
    with pytest.raises(VastError) as e:
        run(VastHttpClient(KEY).balance_usd())
    assert e.value.code == "unavailable"


@respx.mock
def test_vast_network_failure_maps_to_unavailable():
    respx.get(f"{BASE}/users/current/").mock(side_effect=httpx.ConnectTimeout("timed out"))
    with pytest.raises(VastError) as e:
        run(VastHttpClient(KEY).balance_usd())
    assert e.value.code == "unavailable"


@respx.mock
def test_vast_show_instance_maps_state_and_missing():
    respx.get(f"{BASE}/instances/4242/").mock(return_value=httpx.Response(200, json={"instances": raw_instance()}))
    respx.get(f"{BASE}/instances/5/").mock(return_value=httpx.Response(200, json={"instances": raw_instance(id=5, actual_status=None)}))
    respx.get(f"{BASE}/instances/6/").mock(return_value=httpx.Response(200, json={"instances": raw_instance(id=6, actual_status="exited")}))
    respx.get(f"{BASE}/instances/7/").mock(return_value=httpx.Response(200, json={"instances": None}))
    respx.get(f"{BASE}/instances/8/").mock(
        return_value=httpx.Response(404, json={"success": False, "error": "not_found", "msg": "Instance not found"})
    )
    c = VastHttpClient(KEY)
    info = run(c.show_instance(4242))
    assert (info.id, info.label, info.state, info.dph_usd) == (4242, "tuneflow-run_abc", "running", pytest.approx(0.41))
    assert run(c.show_instance(5)).state == "loading"
    assert run(c.show_instance(6)).state == "exited"
    assert run(c.show_instance(7)) is None
    assert run(c.show_instance(8)) is None


@respx.mock
def test_vast_list_instances_follows_pages():
    route = respx.get(f"{V1}/instances/").mock(
        side_effect=[
            httpx.Response(200, json={"success": True, "instances": [raw_instance(id=1)], "next_token": "t2"}),
            httpx.Response(200, json={"success": True, "instances": [raw_instance(id=2, label=None, actual_status="loading")], "next_token": None}),
        ]
    )
    out = run(VastHttpClient(KEY).list_instances())
    assert [(i.id, i.label, i.state) for i in out] == [(1, "tuneflow-run_abc", "running"), (2, "", "loading")]
    assert route.calls[1].request.url.params["after_token"] == "t2"


@respx.mock
def test_vast_destroy_missing_is_ok():
    ok = respx.delete(f"{BASE}/instances/1/").mock(
        return_value=httpx.Response(200, json={"success": True, "msg": "Instance destroyed successfully"})
    )
    respx.delete(f"{BASE}/instances/2/").mock(
        return_value=httpx.Response(404, json={"success": False, "error": "not_found", "msg": "Instance not found"})
    )
    c = VastHttpClient(KEY)
    run(c.destroy_instance(1))
    run(c.destroy_instance(2))  # already gone: not an error
    assert ok.called


@respx.mock
def test_vast_destroy_auth_failure_still_raises():
    respx.delete(f"{BASE}/instances/1/").mock(
        return_value=httpx.Response(404, json={"success": False, "error": "auth_error", "msg": "Invalid user key"})
    )
    with pytest.raises(VastError) as e:
        run(VastHttpClient(KEY).destroy_instance(1))
    assert e.value.code == "auth"


@respx.mock
def test_vast_balance_reads_credit():
    respx.get(f"{BASE}/users/current/").mock(return_value=httpx.Response(200, json={"id": 1, "credit": 12.5, "balance": -0.3}))
    assert run(VastHttpClient(KEY).balance_usd()) == pytest.approx(12.5)


@respx.mock
def test_vast_key_never_in_error_detail():
    # A misbehaving server echoes the key back; it must not reach the error (which admins can see).
    respx.post(f"{BASE}/bundles/").mock(
        return_value=httpx.Response(500, json={"error": "boom", "msg": f"bad key {KEY} in Bearer {KEY}"})
    )
    respx.get(f"{BASE}/users/current/").mock(side_effect=httpx.ConnectError(f"failed for {KEY}"))
    c = VastHttpClient(KEY)
    for call in (c.search_offers(OfferQuery(min_gpu_ram_gb=16, max_dph_usd=1)), c.balance_usd()):
        with pytest.raises(VastError) as e:
            run(call)
        assert KEY not in e.value.detail
        assert KEY not in str(e.value)


def test_vast_client_uses_30s_timeout():
    assert VastHttpClient(KEY).timeout == 30.0
