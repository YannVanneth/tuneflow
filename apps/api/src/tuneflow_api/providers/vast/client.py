"""VastClient over the real Vast.ai REST API (https://docs.vast.ai/api-reference).

Endpoints used (base https://console.vast.ai/api/v0 unless noted):
    POST   /bundles/            search offers (filters as {"field": {"op": value}}, gpu_ram in MB)
    PUT    /asks/{offer_id}/    rent an offer -> {"success": true, "new_contract": <instance id>}
    GET    /instances/{id}/     -> {"instances": {...}}
    GET    /api/v1/instances/   paginated list -> {"instances": [...], "next_token": ...}
    DELETE /instances/{id}/     404 "not_found" when the instance is already gone
    GET    /users/current/      account, with the credit balance

The key travels only in the Authorization header and is scrubbed from every error detail.
"""

from __future__ import annotations

from typing import Any

import httpx

from tuneflow_api.providers.vast.types import (
    InstanceInfo,
    InstanceState,
    Offer,
    OfferQuery,
    VastError,
    VastErrorCode,
)

TIMEOUT_S = 30.0
SEARCH_LIMIT = 64
LIST_PAGE_LIMIT = 25  # the v1 list endpoint's maximum
LIST_MAX_PAGES = 40

_STATE: dict[str, InstanceState] = {
    "running": "running",
    "loading": "loading",
    "created": "loading",
    "scheduling": "loading",
    "exited": "exited",
    "stopped": "exited",
    "offline": "exited",
}
_CREDIT_WORDS = ("credit", "funds", "balance")


class VastHttpClient:
    def __init__(self, api_key: str, base_url: str = "https://console.vast.ai/api/v0"):
        self._key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = TIMEOUT_S

    # --- plumbing ---
    def _scrub(self, text: str) -> str:
        return text.replace(self._key, "***") if self._key else text

    def _error(self, code: VastErrorCode, detail: str) -> VastError:
        return VastError(code, self._scrub(detail)[:500])

    async def _request(self, method: str, url: str, **kw: Any) -> httpx.Response:
        headers = {"Authorization": f"Bearer {self._key}", "Accept": "application/json"}
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as http:
                return await http.request(method, url, headers=headers, **kw)
        except httpx.HTTPError as e:
            raise self._error("unavailable", f"{method} {_path(url)}: {type(e).__name__}: {e}") from None

    def _check(self, r: httpx.Response, *, on_create: bool = False) -> dict[str, Any]:
        """The JSON body of a successful reply, or the matching VastError."""
        body = _json(r)
        if r.is_success and body.get("success") is not False:
            return body
        err = str(body.get("error") or "").lower()
        msg = str(body.get("msg") or body.get("message") or body.get("detail") or r.text[:200])
        detail = f"{r.request.method} {_path(str(r.request.url))} -> {r.status_code} {err}: {msg}"
        low = f"{err} {msg}".lower()
        if r.status_code in (401, 403) or err == "auth_error":
            raise self._error("auth", detail)
        if r.status_code == 402 or any(w in low for w in _CREDIT_WORDS):
            raise self._error("insufficient_credit", detail)
        if on_create and (r.status_code in (404, 410) or "no_such_ask" in low):
            raise self._error("offer_gone", detail)
        if r.status_code == 429 or r.status_code >= 500:
            raise self._error("unavailable", detail)
        raise self._error("unknown", detail)

    # --- VastClient ---
    async def search_offers(self, query: OfferQuery) -> list[Offer]:
        base_body = {
            "verified": {"eq": True},
            "rentable": {"eq": True},
            "rented": {"eq": False},
            "num_gpus": {"eq": query.num_gpus},
            "gpu_ram": {"gte": round(query.min_gpu_ram_gb * 1024)},
            "dph_total": {"lte": query.max_dph_usd},
            "reliability": {"gte": query.min_reliability},
            "inet_down": {"gte": query.min_inet_down_mbps},
            "cuda_max_good": {"gte": query.min_cuda},
            "disk_space": {"gte": query.min_disk_gb},
            "allocated_storage": query.min_disk_gb,
            "order": [["dph_total", "asc"]],
            "limit": SEARCH_LIMIT,
        }
        types = ("ondemand", "bid") if query.include_interruptible else ("ondemand",)
        offers: list[Offer] = []
        for offer_type in types:
            body = {**base_body, "type": offer_type}
            data = self._check(await self._request("POST", f"{self.base_url}/bundles/", json=body))
            raw = data.get("offers") or []
            if isinstance(raw, dict):
                raw = [raw]
            offers.extend(
                o for o in (_offer(x, interruptible=(offer_type == "bid")) for x in raw) if o is not None
            )
        return offers

    async def create_instance(
        self, offer_id: int, *, image: str, env: dict[str, str], disk_gb: float, label: str, onstart: str,
        bid_price_usd: float | None = None,
    ) -> int:
        body: dict[str, Any] = {
            "client_id": "me",
            "image": image,
            "env": env,
            "disk": disk_gb,
            "label": label,
            "onstart": onstart,
            "runtype": "ssh",
            "target_state": "running",
            "cancel_unavail": True,  # fail now (-> offer_gone) instead of waiting on a busy machine
        }
        if bid_price_usd is not None:
            body["price"] = bid_price_usd
        r = await self._request("PUT", f"{self.base_url}/asks/{offer_id}/", json=body)
        data = self._check(r, on_create=True)
        try:
            return int(data["new_contract"])
        except (KeyError, TypeError, ValueError):
            raise self._error("unknown", f"create answered without an instance id: {r.text[:200]}") from None

    async def show_instance(self, instance_id: int) -> InstanceInfo | None:
        r = await self._request("GET", f"{self.base_url}/instances/{instance_id}/")
        if _is_not_found(r):
            return None
        raw = self._check(r).get("instances")
        if isinstance(raw, list):
            raw = raw[0] if raw else None
        return _instance(raw) if isinstance(raw, dict) and raw else None

    async def list_instances(self) -> list[InstanceInfo]:
        url = f"{_v1(self.base_url)}/instances/"
        out: list[InstanceInfo] = []
        token: str | None = None
        for _ in range(LIST_MAX_PAGES):
            params: dict[str, Any] = {"limit": LIST_PAGE_LIMIT}
            if token:
                params["after_token"] = token
            data = self._check(await self._request("GET", url, params=params))
            out += [i for i in (_instance(x) for x in data.get("instances") or []) if i is not None]
            token = data.get("next_token")
            if not token:
                break
        return out

    async def destroy_instance(self, instance_id: int) -> None:
        r = await self._request("DELETE", f"{self.base_url}/instances/{instance_id}/")
        if _is_not_found(r):
            return  # already gone
        self._check(r)

    async def balance_usd(self) -> float:
        data = self._check(await self._request("GET", f"{self.base_url}/users/current/"))
        value = data.get("credit", data.get("balance"))
        try:
            return float(value or 0.0)
        except (TypeError, ValueError):
            return 0.0


def _json(r: httpx.Response) -> dict[str, Any]:
    try:
        body = r.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _path(url: str) -> str:
    return httpx.URL(url).path


def _v1(base_url: str) -> str:
    return base_url[: -len("/v0")] + "/v1" if base_url.endswith("/v0") else base_url


def _is_not_found(r: httpx.Response) -> bool:
    """Vast answers a missing instance with 404 "not_found"; an unknown key is also a 404 ("auth_error")."""
    return r.status_code == 404 and str(_json(r).get("error") or "").lower() != "auth_error"


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value) if value is not None else default
    except (TypeError, ValueError):
        return default


def _offer(x: Any, *, interruptible: bool = False) -> Offer | None:
    if not isinstance(x, dict) or x.get("id") is None or not x.get("gpu_name"):
        return None
    try:
        dph = _num(x.get("dph_total"))
        if interruptible and dph <= 0 and x.get("min_bid") is not None:
            dph = _num(x.get("min_bid"))
        return Offer(
            id=int(x["id"]),
            gpu_name=str(x["gpu_name"]),
            num_gpus=int(x.get("num_gpus") or 1),
            gpu_ram_gb=_num(x.get("gpu_ram")) / 1024,
            dph_usd=dph,
            reliability=_num(x.get("reliability", x.get("reliability2"))),
            inet_down_mbps=_num(x.get("inet_down")),
            cuda=_num(x.get("cuda_max_good")),
            disk_gb=_num(x.get("disk_space")),
            dlperf=_num(x["dlperf"]) if x.get("dlperf") is not None else None,
            inet_up_cost_per_gb=max(0.0, _num(x.get("inet_up_cost"))),
            inet_down_cost_per_gb=max(0.0, _num(x.get("inet_down_cost"))),
            interruptible=interruptible,
        )
    except (TypeError, ValueError):
        return None


def _ports(raw: Any) -> dict[str, int] | None:
    if not isinstance(raw, dict):
        return None
    out: dict[str, int] = {}
    for key, entries in raw.items():
        if isinstance(entries, list) and entries and isinstance(entries[0], dict):
            hp = entries[0].get("HostPort")
            if hp is not None:
                try:
                    out[str(key)] = int(hp)
                except (TypeError, ValueError):
                    pass
    return out or None


def _instance(x: Any) -> InstanceInfo | None:
    if not isinstance(x, dict) or x.get("id") is None:
        return None
    status = x.get("actual_status")
    state: InstanceState = "loading" if status is None else _STATE.get(str(status).lower(), "unknown")
    ip = x.get("public_ipaddr")
    return InstanceInfo(
        id=int(x["id"]),
        label=str(x.get("label") or ""),
        state=state,
        dph_usd=_num(x.get("dph_total")),
        public_ip=str(ip).strip() if ip else None,
        ports=_ports(x.get("ports")),
    )
