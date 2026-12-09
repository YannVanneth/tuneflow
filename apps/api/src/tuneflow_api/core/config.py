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
PLAYGROUND_LLAMA_URL = os.environ.get("TUNEFLOW_PLAYGROUND_LLAMA_URL", "http://llama:8080")

# GPU demo mode, for trying the whole flow with no Vast.ai account: nothing is rented and nothing is charged.
# Only the literal "1" turns it on (docker-compose.demo.yml); it is never on by default.
DEMO_GPU = os.environ.get("TUNEFLOW_DEMO_GPU") == "1"
# How long one simulated training takes, start to finish (tests shorten it).
DEMO_GPU_SECONDS = float(os.environ.get("TUNEFLOW_DEMO_GPU_SECONDS", "180"))

# AI demo mode, for making training examples with no AI provider: a built-in demo AI writes them from the files'
# own sentences, at no cost (llm/demo.py). Only "1" turns it on; GPU demo mode turns it on too.
DEMO_LLM = os.environ.get("TUNEFLOW_DEMO_LLM") == "1" or DEMO_GPU
