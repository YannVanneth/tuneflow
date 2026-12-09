"""Fire-and-forget arq enqueue helper for run-ended notifications.

`runs/lifecycle.py:finalize` calls `enqueue_notify(run_id)` synchronously after committing the final run status.
It never waits on Redis and never raises, so a notification outage can never delay or break run finalization.
"""

from __future__ import annotations

import asyncio
import logging

from tuneflow_api.core import config

log = logging.getLogger(__name__)
_PENDING_TASKS: set[asyncio.Task] = set()


async def _enqueue_arq(run_id: str) -> None:
    pool = None
    try:
        from arq import create_pool
        from arq.connections import RedisSettings

        rs = RedisSettings.from_dsn(config.DEFAULT_REDIS_URL)
        rs.conn_timeout = 2
        rs.conn_retries = 0
        pool = await create_pool(rs)
        await pool.enqueue_job("notify_run", run_id, _job_id=f"notify:{run_id}")
    except asyncio.CancelledError:
        return
    except Exception as exc:  # noqa: BLE001 - notification queueing must never crash callers
        log.warning("could not queue notification for %s: %s", run_id, exc)
    finally:
        if pool is not None:
            try:
                await pool.aclose()
            except Exception as exc:  # noqa: BLE001
                log.debug("closing notification redis pool failed: %s", exc)


def enqueue_notify(run_id: str) -> None:
    """Schedule the arq `notify_run` job if an event loop is running; never waits and never raises."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    task = loop.create_task(_enqueue_arq(run_id))
    _PENDING_TASKS.add(task)
    task.add_done_callback(_PENDING_TASKS.discard)
