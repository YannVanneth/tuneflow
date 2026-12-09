"""Schemas and constants for the browser chat playground."""

from __future__ import annotations

from datetime import timedelta
from typing import Literal

from pydantic import BaseModel, Field

# Models up to ~3B (e.g. Llama 3.2 3B at 3.2B) fit in server CPU RAM at Q4 (~2 GB) and reply at usable speed; 7B+ is too slow on CPU.
CPU_MAX_MODEL_SIZE_B: float = 4.0

CPU_IDLE_TIMEOUT = timedelta(minutes=10)
GPU_MAX_DURATION = timedelta(minutes=15)
GPU_IDLE_TIMEOUT = timedelta(minutes=10)
GPU_BOOT_TIMEOUT = timedelta(minutes=10)
CACHE_MAX_BYTES = 8 * 1024 * 1024 * 1024  # 8 GiB LRU cache under /data/playground

PlaygroundMode = Literal["cpu", "gpu"]
PlaygroundState = Literal["starting", "ready", "stopped", "failed", "destroy_failed"]


class CpuOption(BaseModel):
    available: bool
    busy: bool = False
    reason: str | None = None
    max_model_size_b: float = CPU_MAX_MODEL_SIZE_B
    idle_minutes: int = 10


class GpuOption(BaseModel):
    available: bool
    can_start: bool
    reason: str | None = None
    price_usd: float | None = None
    dph_usd: float | None = None
    gpu_name: str | None = None
    max_minutes: int = 15
    available_budget_usd: float = 0.0
    over_budget: bool = False


class PlaygroundSessionOut(BaseModel):
    """Public session view. Never includes backend_url, backend_token, or Vast host/port."""

    id: str
    run_id: str
    mode: PlaygroundMode
    status: PlaygroundState
    gpu_name: str | None = None
    dph_usd: float = 0.0
    max_cost_usd: float = 0.0
    spent_usd: float = 0.0
    seconds_left: int | None = None
    error: str | None = None


class PlaygroundStatus(BaseModel):
    run_id: str
    run_name: str
    model_id: str
    model_label: str
    run_ready: bool
    cpu: CpuOption
    gpu: GpuOption
    session: PlaygroundSessionOut | None = None


class StartPlaygroundRequest(BaseModel):
    mode: PlaygroundMode


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1, max_length=16_000)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=60)
