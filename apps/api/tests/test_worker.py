import asyncio
import logging

from arq.connections import RedisSettings

from tuneflow_api.core import config


def test_worker_settings_use_default_redis_and_heartbeat_cron():
    from tuneflow_api.worker import WorkerSettings, heartbeat

    expected = RedisSettings.from_dsn(config.DEFAULT_REDIS_URL)
    assert WorkerSettings.redis_settings.host == expected.host
    assert WorkerSettings.redis_settings.port == expected.port
    assert WorkerSettings.redis_settings.database == expected.database
    assert any(job.coroutine is heartbeat for job in WorkerSettings.cron_jobs)


def test_heartbeat_logs(caplog):
    from tuneflow_api.worker import heartbeat

    with caplog.at_level(logging.INFO, logger="tuneflow_api.worker"):
        asyncio.run(heartbeat({}))
    assert "heartbeat" in caplog.text
