"""The Vast.ai contract the run lifecycle is built against.

providers/vast/client.py implements VastClient over the real REST API; tests use tests/fakes/vast.py.
Never rent a real GPU in tests.
"""

from dataclasses import dataclass
from typing import Literal, Protocol


@dataclass(frozen=True)
class OfferQuery:
    min_gpu_ram_gb: float
    max_dph_usd: float  # never rent above this hourly price
    min_reliability: float = 0.98
    min_inet_down_mbps: float = 200
    min_cuda: float = 12.1
    min_disk_gb: float = 60
    num_gpus: int = 1
    include_interruptible: bool = False


@dataclass(frozen=True)
class Offer:
    id: int
    gpu_name: str
    num_gpus: int
    gpu_ram_gb: float  # per GPU
    dph_usd: float  # total price per hour, storage included
    reliability: float
    inet_down_mbps: float
    cuda: float
    disk_gb: float
    dlperf: float | None = None  # Vast's deep-learning performance score (higher is faster)
    inet_up_cost_per_gb: float = 0.0  # some hosts bill internet traffic per GB, on top of dph
    inet_down_cost_per_gb: float = 0.0
    interruptible: bool = False  # True for Vast.ai bid (interruptible) offers that can be outbid/reclaimed


InstanceState = Literal["loading", "running", "exited", "unknown"]


@dataclass(frozen=True)
class InstanceInfo:
    id: int
    label: str
    state: InstanceState
    dph_usd: float
    public_ip: str | None = None
    ports: dict[str, int] | None = None


VastErrorCode = Literal["auth", "insufficient_credit", "offer_gone", "unavailable", "unknown"]


class VastError(Exception):
    """A Vast.ai call failed. `code` decides what the lifecycle does; `detail` is technical."""

    def __init__(self, code: VastErrorCode, detail: str = ""):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


class VastClient(Protocol):
    async def search_offers(self, query: OfferQuery) -> list[Offer]: ...

    async def create_instance(
        self, offer_id: int, *, image: str, env: dict[str, str], disk_gb: float, label: str, onstart: str,
        bid_price_usd: float | None = None,
    ) -> int:
        """Rent the offer; returns the new instance id. Raises VastError("offer_gone") if it was taken."""

    async def show_instance(self, instance_id: int) -> InstanceInfo | None:
        """None when the instance no longer exists."""

    async def list_instances(self) -> list[InstanceInfo]: ...

    async def destroy_instance(self, instance_id: int) -> None:
        """Idempotent: destroying an instance that is already gone is not an error."""

    async def balance_usd(self) -> float: ...
