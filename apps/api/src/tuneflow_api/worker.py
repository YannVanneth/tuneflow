"""Background worker (arq). Run with: arq tuneflow_api.worker.WorkerSettings

Jobs: start_run, cancel_run, teardown_run, generate_build (queued by the API; up to 6 hours, see
GENERATE_TIMEOUT_S). Without a Vast.ai key the jobs and crons
still run: runs are stopped and every machine that cannot be destroyed is logged loudly each minute. Crons: watchdog every minute and the
orphan sweep every 5 minutes; together they guarantee every rented GPU is shut down (runs/lifecycle.py).
end_stuck_builds, once a minute, ends any build still making examples with no progress for 30 minutes and
frees its budget hold.
The job context carries a session factory, the instance keys and a Vast client factory; tests put a
FakeVast factory in it.
"""

import asyncio
import logging
from contextlib import asynccontextmanager

from arq import cron
from arq.connections import RedisSettings
from arq.worker import func

from tuneflow_api.connection_tests import resolve_public_url
from tuneflow_api.core import config
from tuneflow_api.core.instance_key import install_id, load_or_create_instance_keys
from tuneflow_api.db import Base, make_session_factory
from tuneflow_api.models import Run
from tuneflow_api.providers.vast.demo import DemoVast
from tuneflow_api.providers.vast.factory import get_vast_client
from tuneflow_api.runs import lifecycle
from tuneflow_api.settings_service import SettingsService

log = logging.getLogger(__name__)
_DEMO_VAST = DemoVast()
# Longer than the biggest plan takes (5000 examples is about 1700 AI calls, 4 at a time, ~30 s each). On
# the timeout arq cancels the job, and run_build ends the build and frees its hold (builds/generate.py).
# It runs once (max_tries=1): arq re-queues a job cut off by a restart, which must not pay again. A build
# left behind is ended by end_stuck_builds; run_build itself also skips what was already made and paid for.
GENERATE_TIMEOUT_S = 6 * 3600
# One AI call may take up to 15 minutes (a 300 s timeout, tried 3 times); no saved progress for longer than
# this means the job is gone.
STUCK_BUILD_MINUTES = 30


async def startup(ctx: dict) -> None:
    # arq's CLI only configures its own "arq" logger; make ours visible in `docker compose logs`.
    if not log.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(name)s: %(message)s"))
        for name in (
            "tuneflow_api.worker",
            "tuneflow_api.runs.lifecycle",
            "tuneflow_api.builds.generate",
            "tuneflow_api.notify",
        ):
            logging.getLogger(name).addHandler(handler)
            logging.getLogger(name).setLevel(logging.INFO)
    if "session_factory" not in ctx:
        ctx["session_factory"] = make_session_factory(config.DEFAULT_DATABASE_URL)
        from tuneflow_api import models  # noqa: F401  (register tables)

        Base.metadata.create_all(ctx["session_factory"].kw["bind"])
    ctx.setdefault("keys", load_or_create_instance_keys(config.DEFAULT_DATA_DIR))
    ctx.setdefault("vast_factory", get_vast_client)
    log.info("worker started")


async def heartbeat(ctx: dict) -> None:
    log.info("worker heartbeat")


@asynccontextmanager
async def _session(ctx: dict):
    db = ctx["session_factory"]()
    try:
        yield db, SettingsService(db, ctx["keys"])
    finally:
        db.close()


@asynccontextmanager
async def _vast(ctx: dict, settings: SettingsService):
    """The Vast client for the saved key, or None when Vast is not connected. In GPU demo mode, the pretend
    Vast.ai: the API runs demo jobs itself (runs/demo.py), so the worker's crons only watch demo machines."""
    if config.DEMO_GPU:
        yield _DEMO_VAST
        return
    key = settings.get("vast.api_key")
    if not key:
        yield None
        return
    client = ctx["vast_factory"](key)
    try:
        yield client
    finally:
        close = getattr(client, "aclose", None)
        if close is not None:
            await close()


async def start_run(ctx: dict, run_id: str) -> None:
    async with _session(ctx) as (db, settings):
        try:
            await _start_run(ctx, db, settings, run_id)
        except Exception as exc:
            # Crashed before lifecycle.start_run took over (it handles its own failures): don't leave the run
            # queued, holding its cap against the monthly budget. Nothing was rented yet.
            log.exception("start_run job for %s crashed", run_id)
            db.rollback()
            run = db.get(Run, run_id)
            if run is not None and run.status in ("queued", "preempted"):
                lifecycle.finalize(db, run, "failed", "unknown", f"the start job crashed: {type(exc).__name__}")


async def _start_run(ctx: dict, db, settings: SettingsService, run_id: str) -> None:
    async with _vast(ctx, settings) as vast:
        run = db.get(Run, run_id)
        if run is None or run.status not in ("queued", "preempted"):
            return
        if vast is None:
            lifecycle.finalize(db, run, "failed", "vast_not_connected")
            return
        public_url = await asyncio.to_thread(resolve_public_url, settings.get_group("public_url"))
        if not public_url:
            lifecycle.finalize(db, run, "failed", "download_failed",
                               "no public address: set one in Settings or start the built-in tunnel")
            return
        await lifecycle.start_run(
            db, vast, run_id,
            public_url=public_url,
            image=settings.get("defaults.runner_image"),
            hmac_key=ctx["keys"].hmac_key,
            team_cap_usd=float(settings.get("defaults.run_max_spend_usd")),
            hf_token=settings.get("huggingface.fallback_token"),
            gguf_quant=settings.get("defaults.gguf_quant"),
        )


async def cancel_run(ctx: dict, run_id: str) -> None:
    async with _session(ctx) as (db, settings), _vast(ctx, settings) as vast:
        await lifecycle.cancel_run(db, vast, run_id)


async def teardown_run(ctx: dict, run_id: str) -> None:
    async with _session(ctx) as (db, settings), _vast(ctx, settings) as vast:
        await lifecycle.finish_run(db, vast, run_id)


async def notify_run(ctx: dict, run_id: str) -> None:
    """Deliver a run-ended notification (notify/service.py). Never raises."""
    from tuneflow_api.notify.service import notify_run_ended

    async with _session(ctx) as (db, settings):
        try:
            await notify_run_ended(db, settings, ctx["keys"], run_id)
        except Exception as exc:  # noqa: BLE001 - a notification failure never retries or breaks anything
            log.warning("notification job for %s failed: %s", run_id, exc)


async def generate_build(ctx: dict, build_id: str, plan: dict) -> None:
    """Make training examples for a build (builds/generate.py) with the connected AI."""
    from tuneflow_api.builds.estimate import GenPlan
    from tuneflow_api.builds.generate import run_build
    from tuneflow_api.llm.factory import get_llm
    from tuneflow_api.llm.types import LlmError
    from tuneflow_api.models import DatasetBuild

    async with _session(ctx) as (db, settings):
        try:
            llm = ctx["llm_factory"](settings) if "llm_factory" in ctx else get_llm(settings)
        except LlmError as exc:
            build = db.get(DatasetBuild, build_id)
            if build is not None and build.status == "generating":
                build.status, build.error_code, build.error_detail = "failed", "llm_not_connected", exc.detail
                db.commit()
            return
    await run_build(ctx["session_factory"], build_id, llm, GenPlan.from_dict(plan))


async def end_stuck_builds(ctx: dict) -> None:
    from tuneflow_api.builds.generate import end_stuck_builds as end_stuck

    async with _session(ctx) as (db, _settings):
        end_stuck(db, STUCK_BUILD_MINUTES)


async def watchdog(ctx: dict) -> None:
    async def enqueue(fn: str, run_id: str) -> None:
        redis = ctx.get("redis")
        if redis is not None:
            await redis.enqueue_job(fn, run_id)

    async with _session(ctx) as (db, settings), _vast(ctx, settings) as vast:
        await lifecycle.watchdog(db, vast, enqueue=enqueue)
        from tuneflow_api.playground.service import playground_watchdog

        await playground_watchdog(db, vast)


async def orphan_sweep(ctx: dict) -> None:
    async with _session(ctx) as (db, settings), _vast(ctx, settings) as vast:
        await lifecycle.orphan_sweep(db, vast, install_id=install_id(ctx["keys"].hmac_key))


class WorkerSettings:
    redis_settings = RedisSettings.from_dsn(config.DEFAULT_REDIS_URL)
    functions = (
        start_run,
        cancel_run,
        teardown_run,
        notify_run,
        func(generate_build, timeout=GENERATE_TIMEOUT_S, max_tries=1),
    )
    cron_jobs = (
        cron(heartbeat, second=0),  # once a minute
        cron(watchdog, second=30, run_at_startup=True),  # once a minute
        cron(orphan_sweep, minute=set(range(0, 60, 5)), second=15, run_at_startup=True),
        cron(end_stuck_builds, second=45, run_at_startup=True),  # once a minute
    )
    on_startup = startup
