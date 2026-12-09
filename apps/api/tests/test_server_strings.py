"""Every plain sentence the API sends about making examples, and every Autopilot sentence, that the web shows to people. The web needs Khmer
for each one (apps/web/tests/unit/server-strings-khmer.test.ts reads the list this keeps up to date).

Templates use {name} placeholders; the web matches the filled-in sentence against them. After changing a
sentence, run `TF_WRITE_SERVER_STRINGS=1 uv run pytest tests/test_server_strings.py` and add its Khmer to
apps/web/lib/i18n/km-builds.ts (Autopilot sentences: km-autopilot.ts).
"""

import json
import os
from pathlib import Path

from tuneflow_api.autopilot.rules import SENTENCES
from tuneflow_api.builds.errors import BUILD_ERRORS
from tuneflow_api.builds.estimate import EXPLAIN
from tuneflow_api.builds.export import TOO_FEW
from tuneflow_api.routers import build_examples, builds

LIST = Path(__file__).resolve().parents[2] / "web" / "tests" / "fixtures" / "server-strings.json"


def server_strings() -> dict[str, list[str]]:
    routes = [build_examples.NOT_FOUND, build_examples.EXAMPLE_NOT_FOUND, build_examples.NO_TEXT,
              build_examples.BUSY, build_examples.NOT_REVIEWING, build_examples.BAD_TURNS,
              build_examples.WORKER_DOWN, builds.NOT_FOUND, builds.SOURCE_NOT_FOUND, builds.LOCKED, builds.BUSY_DELETE, TOO_FEW]
    return {
        "build_errors": list(BUILD_ERRORS.values()),
        "estimate_explanations": list(EXPLAIN.values()),
        "build_routes": sorted(set(routes)),
        "autopilot": list(SENTENCES.values()),
    }


def test_the_list_for_the_web_is_up_to_date():
    current = json.dumps(server_strings(), indent=2, ensure_ascii=False) + "\n"
    if os.environ.get("TF_WRITE_SERVER_STRINGS"):
        LIST.write_text(current, encoding="utf-8")
    assert LIST.read_text(encoding="utf-8") == current, (
        "The sentences changed: run TF_WRITE_SERVER_STRINGS=1 uv run pytest tests/test_server_strings.py, then "
        "add their Khmer to apps/web/lib/i18n/km-builds.ts")
