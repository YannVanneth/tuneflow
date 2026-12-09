"""GPU demo mode (core/config.py DEMO_GPU): try the whole flow with no Vast.ai account. Nothing is rented and
nothing is charged.

When demo mode is on, the API runs the run jobs itself instead of queueing them for the arq worker (so a demo
works with no worker at all, e.g. in the Playwright tests):
- start_run / cancel_run / teardown_run go through the real runs/lifecycle.py with a DemoVast;
- "renting" a machine starts a simulated runner that POSTs real runner events (events.schema.json) to the run's
  own callback route, with the run's events token, over DEMO_GPU_SECONDS: starting, prepare_data,
  load_and_train with ~40 metric events, evaluate, compare, merge, export_gguf, upload, succeeded, plus a
  heartbeat every 30 s;
- a watchdog loop refreshes spend from the demo price, so the cost on the run page moves;
- destroying the machine (Stop training, or the run ending) cancels the simulation.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import math
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI

from tuneflow_api.core import config
from tuneflow_api.estimator.catalog import MODELS
from tuneflow_api.models import Run
from tuneflow_api.providers.vast.demo import DemoVast
from tuneflow_api.runs import lifecycle
from tuneflow_api.runs.jobspec_compiler import CALLBACK_TOKEN_ENV
from tuneflow_api.runs.schemas import ACTIVE_PHASES
from tuneflow_api.settings_service import SettingsService

log = logging.getLogger(__name__)

# The simulated runner talks to this app in-process, so the address in its JobSpec is never dialled.
DEMO_PUBLIC_URL = "http://localhost:8000"
DEMO_IMAGE = "tuneflow-demo-runner"
WATCH_SECONDS = 10.0  # how often spend is refreshed while a demo run is going
HEARTBEAT_SECONDS = 30
N_METRICS = 40

# Share of the whole run each step takes (adds up to 1).
STEPS: list[tuple[str, float]] = [
    ("starting", 0.06), ("prepare_data", 0.05), ("load_and_train", 0.60), ("evaluate", 0.06), ("compare", 0.05),
    ("merge", 0.05), ("export_gguf", 0.07), ("upload", 0.06),
]


def _gguf_bytes(hf_id: str) -> int:
    """About 4.8 bits per parameter at q4_k_m."""
    size_b = next((m.size_b for m in MODELS if m.hf_id == hf_id), 3.2)
    return int(size_b * 1e9 * 0.6)


def demo_script(run_id: str, spec: dict, *, seconds: float) -> list[tuple[float, dict]]:
    """(seconds from the start, event without run_id/seq/ts), in order. Pure, so it is easy to test."""
    model = (spec.get("model") or {}).get("base", "")
    hf_repo = next((o.get("repo_id") for o in spec.get("outputs") or [] if o.get("type") == "hf_hub"), None)
    script: list[tuple[float, dict]] = []
    at = 0.0
    for status, share in STEPS:
        span = seconds * share
        script.append((at, {"kind": "status", "status": status, "message": ""}))
        if status == "starting":
            script.append((at, {"kind": "log", "level": "info",
                                "line": "Demo mode: this machine is simulated. Nothing is rented or charged."}))
        elif status == "prepare_data":
            script.append((at + span / 2, {"kind": "log", "level": "info",
                                           "line": "Downloaded the training file and checked every line."}))
        elif status == "load_and_train":
            script.append((at, {"kind": "log", "level": "info", "line": f"Loaded {model or 'the model'} in 4-bit."}))
            for i in range(1, N_METRICS + 1):
                p = i / N_METRICS
                wobble = 0.03 * math.sin(i * 1.7)
                script.append((at + span * p, {"kind": "metric", "step": i * 5, "values": {
                    "loss": round(0.55 + 1.65 * math.exp(-3.2 * p) + wobble, 4),
                    "progress": round(p, 4),
                    "tokens_per_sec": round(2400 + 180 * math.sin(i * 0.9), 1),
                    "lr": round(2e-4 * (1 - p) + 1e-6, 8),
                    "epoch": round(p, 4),
                }}))
                if i == N_METRICS // 2:
                    script.append((at + span * p, {"kind": "log", "level": "info",
                                                   "line": "Halfway through training; the loss is falling."}))
        elif status == "evaluate":
            script.append((at + span / 2, {"kind": "metric", "step": N_METRICS * 5,
                                           "values": {"eval_loss": 0.71}}))
        elif status == "export_gguf":
            quant = ((spec.get("post") or {}).get("gguf") or ["q4_k_m"])[0]
            script.append((at + span * 0.8, {"kind": "artifact", "artifact_kind": "gguf",
                                             "uri": f"/workspace/out/model-{quant}.gguf",
                                             "size_bytes": _gguf_bytes(model), "meta": {"quant": quant, "demo": True}}))
        elif status == "upload":
            uri = (f"https://huggingface.co/{hf_repo}" if hf_repo
                   else f"https://example.com/tuneflow-demo/{run_id}/adapter")
            script.append((at + span * 0.8, {"kind": "artifact", "artifact_kind": "adapter", "uri": uri,
                                             "meta": {"demo": True}}))
        at += span
    script.append((seconds, {"kind": "status", "status": "succeeded", "message": ""}))
    beat = 0.0
    while beat < seconds:
        script.append((beat, {"kind": "heartbeat"}))
        beat += HEARTBEAT_SECONDS
    script.sort(key=lambda x: x[0])  # stable: events at the same moment keep their order
    return script


Post = Callable[[list[dict]], Awaitable[None]]


async def simulate(post: Post, run_id: str, spec: dict, *, seconds: float,
                   still_running: Callable[[], bool]) -> None:
    """Send the demo script in real time. Stops when the run has ended or was stopped."""
    loop = asyncio.get_running_loop()
    began = loop.time()
    for seq, (at, event) in enumerate(demo_script(run_id, spec, seconds=seconds)):
        delay = began + at - loop.time()
        if delay > 0:
            await asyncio.sleep(delay)
        if not still_running():
            return
        try:
            await post([{"run_id": run_id, "seq": seq, "ts": datetime.now(UTC).isoformat(), **event}])
        except Exception as exc:  # noqa: BLE001 - like a real runner: keep going, the watchdog is the backstop
            log.warning("demo run %s: posting event %s failed: %s", run_id, seq, exc)


class DemoGpu:
    """Everything demo mode runs inside the API process: the run jobs, the simulations and the watchdog."""

    def __init__(self, app: FastAPI):
        self.app = app
        self.vast = DemoVast(simulate=self._simulate)
        self._tasks: set[asyncio.Task] = set()

    def _spawn(self, coro) -> asyncio.Task:
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def enqueue(self, function: str, run_id: str) -> None:
        """Stands in for the arq queue (routers/runs.py get_enqueue)."""
        if function not in ("start_run", "cancel_run", "teardown_run"):
            raise ValueError(f"unknown demo job {function}")
        self._spawn(self._job(function, run_id))

    async def _job(self, function: str, run_id: str) -> None:
        db = self.app.state.session_factory()
        try:
            if function == "start_run":
                settings = SettingsService(db, self.app.state.keys)
                await lifecycle.start_run(
                    db, self.vast, run_id, public_url=DEMO_PUBLIC_URL, image=DEMO_IMAGE,
                    hmac_key=self.app.state.keys.hmac_key,
                    team_cap_usd=float(settings.get("defaults.run_max_spend_usd")),
                    hf_token=settings.get("huggingface.fallback_token"),
                    gguf_quant=settings.get("defaults.gguf_quant"),
                )
            elif function == "cancel_run":
                await lifecycle.cancel_run(db, self.vast, run_id)
            else:
                await lifecycle.finish_run(db, self.vast, run_id)
        except Exception:
            log.exception("demo job %s for %s failed", function, run_id)
        finally:
            db.close()

    def _still_running(self, run_id: str) -> bool:
        db = self.app.state.session_factory()
        try:
            run = db.get(Run, run_id)
            return run is not None and run.status in ACTIVE_PHASES and not run.cancel_requested
        finally:
            db.close()

    async def _simulate(self, run_id: str, env: dict[str, str]) -> None:
        spec = json.loads(base64.b64decode(env[lifecycle.JOBSPEC_ENV]))
        headers = {"Authorization": f"Bearer {env[CALLBACK_TOKEN_ENV]}"}
        events_path = urlparse(spec["callback"]["url"]).path
        transport = httpx.ASGITransport(app=self.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://demo") as client:

            async def post(events: list[dict]) -> None:
                r = await client.post(events_path, json={"events": events}, headers=headers)
                r.raise_for_status()

            await simulate(post, run_id, spec, seconds=config.DEMO_GPU_SECONDS,
                           still_running=lambda: self._still_running(run_id))

    def start(self) -> None:
        self._spawn(self._watch_forever())

    async def _watch_forever(self) -> None:
        while True:
            await asyncio.sleep(WATCH_SECONDS)
            db = self.app.state.session_factory()
            try:
                await lifecycle.watchdog(db, self.vast)
            except Exception:
                log.exception("demo watchdog failed")
            finally:
                db.close()

    async def stop(self) -> None:
        for task in list(self._tasks) + list(self.vast.simulations.values()):
            task.cancel()
        await asyncio.gather(*self._tasks, *self.vast.simulations.values(), return_exceptions=True)
