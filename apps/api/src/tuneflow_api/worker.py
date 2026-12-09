"""Background worker (arq). Run with: arq tuneflow_api.worker.WorkerSettings

M1 only proves the worker is alive: a cron heartbeat that logs. Training jobs,
GPU teardown and orphan sweeps arrive in later milestones."""

import logging

from arq import cron
from arq.connections import RedisSettings

from tuneflow_api.core import config

log = logging.getLogger(__name__)


async def startup(ctx: dict) -> None:
    # arq's CLI only configures its own "arq" logger; make ours visible in `docker compose logs`.
    if not log.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(name)s: %(message)s"))
        log.addHandler(handler)
        log.setLevel(logging.INFO)
    log.info("worker started")


async def heartbeat(ctx: dict) -> None:
    log.info("worker heartbeat")


class WorkerSettings:
    redis_settings = RedisSettings.from_dsn(config.DEFAULT_REDIS_URL)
    functions = ()
    cron_jobs = (cron(heartbeat, second=0),)  # once a minute
    on_startup = startup
