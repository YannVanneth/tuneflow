"""A pretend Vast.ai for GPU demo mode (core/config.py DEMO_GPU). It never calls Vast.ai and never rents anything.

"Renting" records a pretend machine and, when the owner passes `simulate`, starts a simulated runner for it
(runs/demo.py). Destroying the machine stops that simulation.
"""

from __future__ import annotations

import asyncio
import itertools
import logging
from collections.abc import Awaitable, Callable

from tuneflow_api.providers.vast.types import InstanceInfo, Offer, OfferQuery, VastError

log = logging.getLogger(__name__)

# Prices and memory close to what Vast.ai offers for these GPUs.
DEMO_OFFERS: list[Offer] = [
    Offer(id=9001, gpu_name="RTX 3090", num_gpus=1, gpu_ram_gb=24, dph_usd=0.22, reliability=0.995,
          inet_down_mbps=900, cuda=12.4, disk_gb=250, dlperf=42.0),
    Offer(id=9002, gpu_name="RTX 4090", num_gpus=1, gpu_ram_gb=24, dph_usd=0.40, reliability=0.997,
          inet_down_mbps=1200, cuda=12.6, disk_gb=250, dlperf=75.0),
    Offer(id=9003, gpu_name="RTX A6000", num_gpus=1, gpu_ram_gb=48, dph_usd=0.55, reliability=0.996,
          inet_down_mbps=1000, cuda=12.4, disk_gb=300, dlperf=48.0),
    Offer(id=9004, gpu_name="A100 SXM4", num_gpus=1, gpu_ram_gb=80, dph_usd=1.30, reliability=0.998,
          inet_down_mbps=2000, cuda=12.4, disk_gb=500, dlperf=110.0),
]
DEMO_INTERRUPTIBLE_OFFERS: list[Offer] = [
    Offer(id=9101, gpu_name="RTX 3090", num_gpus=1, gpu_ram_gb=24, dph_usd=0.11, reliability=0.995,
          inet_down_mbps=900, cuda=12.4, disk_gb=250, dlperf=42.0, interruptible=True),
    Offer(id=9102, gpu_name="RTX 4090", num_gpus=1, gpu_ram_gb=24, dph_usd=0.20, reliability=0.997,
          inet_down_mbps=1200, cuda=12.6, disk_gb=250, dlperf=75.0, interruptible=True),
]
DEMO_BALANCE_USD = 25.0
LABEL_PREFIX = "tuneflow-"

# (run id, instance env) -> runs until the simulated training ends
Simulate = Callable[[str, dict[str, str]], Awaitable[None]]


class DemoVast:
    """Implements providers.vast.types.VastClient with pretend machines."""

    def __init__(self, simulate: Simulate | None = None):
        self._simulate = simulate
        self.instances: dict[int, InstanceInfo] = {}
        self.simulations: dict[int, asyncio.Task] = {}
        self._destroyed: set[int] = set()
        self._ids = itertools.count(7_000_000)

    @property
    def live_ids(self) -> list[int]:
        return sorted(self.instances)

    async def search_offers(self, query: OfferQuery) -> list[Offer]:
        pool = DEMO_OFFERS + DEMO_INTERRUPTIBLE_OFFERS if query.include_interruptible else DEMO_OFFERS
        return [
            o for o in pool
            if o.gpu_ram_gb * o.num_gpus >= query.min_gpu_ram_gb and o.dph_usd <= query.max_dph_usd
            and o.reliability >= query.min_reliability and o.inet_down_mbps >= query.min_inet_down_mbps
            and o.cuda >= query.min_cuda and o.disk_gb >= query.min_disk_gb and o.num_gpus >= query.num_gpus
        ]

    async def create_instance(
        self, offer_id: int, *, image: str, env: dict[str, str], disk_gb: float, label: str, onstart: str,
        bid_price_usd: float | None = None,
    ) -> int:
        offer = next((o for o in (*DEMO_OFFERS, *DEMO_INTERRUPTIBLE_OFFERS) if o.id == offer_id), None)
        if offer is None:
            raise VastError("offer_gone", f"demo offer {offer_id} does not exist")
        iid = next(self._ids)
        self.instances[iid] = InstanceInfo(iid, label, "running", offer.dph_usd)
        if self._simulate is not None and label.startswith(LABEL_PREFIX):
            # "tuneflow-<install id>-<run id>"; run ids have no "-".
            task = asyncio.create_task(self._simulate(label.rsplit("-", 1)[-1], dict(env)))
            self.simulations[iid] = task
            task.add_done_callback(lambda _t, iid=iid: self.simulations.pop(iid, None))
        return iid

    async def show_instance(self, instance_id: int) -> InstanceInfo | None:
        if instance_id in self._destroyed:
            return None
        # A demo machine "rented" by another process (the API runs the simulations, the worker only watches)
        # never looks dead here, so the worker's watchdog leaves it alone.
        return self.instances.get(instance_id) or InstanceInfo(instance_id, "", "running", 0.0)

    async def list_instances(self) -> list[InstanceInfo]:
        return list(self.instances.values())

    async def destroy_instance(self, instance_id: int) -> None:
        self.instances.pop(instance_id, None)
        self._destroyed.add(instance_id)
        task = self.simulations.pop(instance_id, None)
        if task is not None and not task.done():
            task.cancel()

    async def balance_usd(self) -> float:
        return DEMO_BALANCE_USD
