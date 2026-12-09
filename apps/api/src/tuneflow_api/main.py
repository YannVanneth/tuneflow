from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from tuneflow_api.core import config
from tuneflow_api.core.brand import PRODUCT_NAME
from tuneflow_api.core.instance_key import load_or_create_instance_keys
from tuneflow_api.db import Base, make_session_factory
from tuneflow_api.errors import install_error_handlers
from tuneflow_api.login_limiter import LoginLimiter
from tuneflow_api.routers import (
    admin,
    auth,
    build_examples,
    builds,
    compare,
    datasets,
    estimates,
    notifications,
    playground,
    runner,
    runs,
    settings,
    setup,
    users,
    workflows,
)
from tuneflow_api.tunnel_gate import install_tunnel_gate


def create_app(data_dir: Path | None = None, database_url: str | None = None) -> FastAPI:
    data_dir = data_dir or config.DEFAULT_DATA_DIR
    database_url = database_url or config.DEFAULT_DATABASE_URL

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.keys = load_or_create_instance_keys(data_dir)
        app.state.data_dir = data_dir
        app.state.session_factory = make_session_factory(database_url)
        from tuneflow_api import models  # noqa: F401  (register tables)

        Base.metadata.create_all(app.state.session_factory.kw["bind"])
        if config.DEMO_GPU:  # never on by default: see runs/demo.py
            from tuneflow_api.runs.demo import DemoGpu

            app.state.demo = DemoGpu(app)
            app.state.demo.start()
        try:
            yield
        finally:
            if getattr(app.state, "demo", None) is not None:
                await app.state.demo.stop()
                del app.state.demo

    app = FastAPI(title=f"{PRODUCT_NAME} API", lifespan=lifespan, root_path="")
    install_error_handlers(app)
    install_tunnel_gate(app)
    datasets.install_upload_limit(app)
    builds.install_upload_limit(app)
    app.state.login_limiter = LoginLimiter()

    for module in (setup, auth, settings, users, admin):
        app.include_router(module.router)
    app.include_router(estimates.router)
    app.include_router(datasets.router)
    app.include_router(builds.router)
    app.include_router(runs.router)
    app.include_router(compare.router)
    app.include_router(runner.router)
    app.include_router(build_examples.router)
    app.include_router(workflows.router)
    app.include_router(notifications.router)
    app.include_router(playground.router)

    @app.get("/api/health")
    def health():
        return {"ok": True}

    return app


app = create_app()
