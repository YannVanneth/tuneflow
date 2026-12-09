"""Heartbeat: tells the control plane every 30 s that the runner is alive.

The API destroys the GPU box when heartbeats stop, so this runs on its own thread and
never raises. GPU numbers come from pynvml when it is installed; otherwise they are null.
"""

from __future__ import annotations

import sys
import threading
from collections.abc import Callable
from typing import Any, Self

GpuStats = dict[str, float | None]
NO_GPU: GpuStats = {"gpu_util": None, "gpu_mem_used_mb": None, "gpu_mem_total_mb": None}


def gpu_stats() -> GpuStats:
    """Utilisation and memory of GPU 0, or nulls when there is no GPU or no pynvml."""
    try:
        import pynvml  # type: ignore[import-not-found]

        pynvml.nvmlInit()
        try:
            handle = pynvml.nvmlDeviceGetHandleByIndex(0)
            util = pynvml.nvmlDeviceGetUtilizationRates(handle)
            mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
            return {
                "gpu_util": float(util.gpu),
                "gpu_mem_used_mb": mem.used / 2**20,
                "gpu_mem_total_mb": mem.total / 2**20,
            }
        finally:
            pynvml.nvmlShutdown()
    except Exception:  # noqa: BLE001 - no GPU, no driver or no pynvml: report nulls
        return dict(NO_GPU)


class Heartbeat:
    def __init__(
        self,
        reporter: Any,
        interval: float = 30.0,
        read_gpu: Callable[[], GpuStats] = gpu_stats,
    ):
        self.reporter = reporter
        self.interval = interval
        self.read_gpu = read_gpu
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="tuneflow-heartbeat", daemon=True)

    def start(self) -> Self:
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=5)

    def __enter__(self) -> Self:
        return self.start()

    def __exit__(self, *exc: object) -> None:
        self.stop()

    def beat(self) -> None:
        send = getattr(self.reporter, "heartbeat", None)
        if send is None:
            return
        try:
            send(**self.read_gpu())
        except Exception as exc:  # noqa: BLE001 - a heartbeat problem must never stop the run
            print(f"tuneflow-runner: heartbeat failed ({type(exc).__name__})", file=sys.stderr)

    def _run(self) -> None:
        while True:
            self.beat()
            if self._stop.wait(self.interval):
                return
