"""Fixed internal defaults. No .env file is needed: every user-facing setting lives in the
database and is edited in the UI. The env overrides below exist only for local development
and tests; production (docker compose / all-in-one image) never sets them."""

import os
from pathlib import Path

DEFAULT_DATA_DIR = Path(os.environ.get("TUNEFLOW_DATA_DIR", "/data"))
DEFAULT_DATABASE_URL = os.environ.get(
    "TUNEFLOW_DATABASE_URL", "postgresql+psycopg://tuneflow:tuneflow@db:5432/tuneflow"
)
DEFAULT_REDIS_URL = os.environ.get("TUNEFLOW_REDIS_URL", "redis://redis:6379/0")
TUNNEL_METRICS_URL = os.environ.get("TUNEFLOW_TUNNEL_METRICS_URL", "http://tunnel:2000")
