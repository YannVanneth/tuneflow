"""An in-memory Vast.ai for tests. It implements providers.vast.types.VastClient and records every call.

    vast = FakeVast(offers=[make_offer(1, "RTX 4090", 24, 0.40)])
    vast.fail_next("create_instance", VastError("offer_gone"))
    vast.set_state(instance_id, "exited")   # simulate the machine dying
"""

from __future__ import annotations

import itertools
from typing import Self

from tuneflow_api.providers.vast.types import (
    InstanceInfo,
    InstanceState,
    Offer,
    OfferQuery,
    VastError,
)


def make_offer(
    id: int, gpu_name: str = "RTX 4090", gpu_ram_gb: float = 24, dph_usd: float = 0.40, **kw
) -> Offer:
    base = {"num_gpus": 1, "reliability": 0.995, "inet_down_mbps": 800, "cuda": 12.4, "disk_gb": 200, "dlperf": 60.0}
    base.update(kw)
    return Offer(id=id, gpu_name=gpu_name, gpu_ram_gb=gpu_ram_gb, dph_usd=dph_usd, **base)


class FakeVast:
    def __init__(self, offers: list[Offer] | None = None, balance: float = 50.0):
        self.offers = list(offers or [])
        self.balance = balance
        self.instances: dict[int, InstanceInfo] = {}
        self.created: list[dict] = []  # kwargs of each create_instance call
        self.destroyed: list[int] = []
        self.calls: list[str] = []
        self._ids = itertools.count(1000)
        self._fail: dict[str, list[Exception]] = {}
        self._lost_reply: list[Exception] = []

    # --- test controls ---
    def fail_next(self, method: str, exc: Exception) -> None:
        self._fail.setdefault(method, []).append(exc)

    def lose_next_create_reply(self, exc: Exception) -> None:
        """The next create_instance rents the machine, then raises `exc` as if the reply was lost
        (a timeout or a 5xx after Vast already created it)."""
        self._lost_reply.append(exc)

    def set_state(self, instance_id: int, state: InstanceState) -> None:
        i = self.instances[instance_id]
        self.instances[instance_id] = InstanceInfo(
            i.id, i.label, state, i.dph_usd, public_ip=i.public_ip, ports=i.ports
        )

    def set_endpoint(self, instance_id: int, public_ip: str, port: int, container_port: str = "8000/tcp") -> None:
        i = self.instances[instance_id]
        ports = dict(i.ports or {})
        ports[container_port] = port
        self.instances[instance_id] = InstanceInfo(
            i.id, i.label, i.state, i.dph_usd, public_ip=public_ip, ports=ports
        )

    def add_stray(self, label: str, dph_usd: float = 0.5) -> int:
        """An instance this app did not record (e.g. left over after a crash)."""
        iid = next(self._ids)
        self.instances[iid] = InstanceInfo(iid, label, "running", dph_usd)
        return iid

    @property
    def live_ids(self) -> list[int]:
        return sorted(self.instances)

    def _maybe_fail(self, method: str) -> None:
        self.calls.append(method)
        if self._fail.get(method):
            raise self._fail[method].pop(0)

    # --- VastClient ---
    async def search_offers(self, query: OfferQuery) -> list[Offer]:
        self._maybe_fail("search_offers")
        return [
            o
            for o in self.offers
            if (query.include_interruptible or not o.interruptible)
            and o.gpu_ram_gb * o.num_gpus >= query.min_gpu_ram_gb
            and o.dph_usd <= query.max_dph_usd
            and o.reliability >= query.min_reliability
            and o.inet_down_mbps >= query.min_inet_down_mbps
            and o.cuda >= query.min_cuda
            and o.disk_gb >= query.min_disk_gb
            and o.num_gpus >= query.num_gpus
        ]

    async def create_instance(
        self, offer_id: int, *, image: str, env: dict[str, str], disk_gb: float, label: str, onstart: str,
        bid_price_usd: float | None = None,
    ) -> int:
        self._maybe_fail("create_instance")
        offer = next((o for o in self.offers if o.id == offer_id), None)
        if offer is None:
            raise VastError("offer_gone", f"offer {offer_id} is no longer available")
        iid = next(self._ids)
        self.instances[iid] = InstanceInfo(iid, label, "loading", offer.dph_usd)
        self.created.append(
            {"offer_id": offer_id, "image": image, "env": env, "disk_gb": disk_gb, "label": label, "onstart": onstart,
             "id": iid, "bid_price_usd": bid_price_usd}
        )
        if self._lost_reply:
            raise self._lost_reply.pop(0)
        return iid

    async def show_instance(self, instance_id: int) -> InstanceInfo | None:
        self._maybe_fail("show_instance")
        return self.instances.get(instance_id)

    async def list_instances(self) -> list[InstanceInfo]:
        self._maybe_fail("list_instances")
        return list(self.instances.values())

    async def destroy_instance(self, instance_id: int) -> None:
        self._maybe_fail("destroy_instance")
        self.instances.pop(instance_id, None)
        self.destroyed.append(instance_id)

    async def balance_usd(self) -> float:
        self._maybe_fail("balance_usd")
        return self.balance

    async def __aenter__(self) -> Self:  # pragma: no cover - convenience
        return self

    async def __aexit__(self, *exc) -> None:  # pragma: no cover
        return None


def raise_auth() -> VastError:
    return VastError("auth", "invalid api key")
