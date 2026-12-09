"""Every plain sentence the API sends about making examples, every Autopilot sentence, every problem a project
check or Start can report, the canvas's step and goal text, and why a training failed, that the web shows to people. The web needs Khmer
for each one (apps/web/tests/unit/server-strings-khmer.test.ts reads the list this keeps up to date).

Templates use {name} placeholders; the web matches the filled-in sentence against them (so a number in a sentence
is a placeholder, and the money sign stays outside it: "${usd}"). After changing a sentence, run
`TF_WRITE_SERVER_STRINGS=1 uv run pytest tests/test_server_strings.py` and add its Khmer to
apps/web/lib/i18n/km-builds.ts (Autopilot, project and canvas sentences: km-autopilot.ts).
"""

import json
import os
from pathlib import Path

from tuneflow_api.autopilot.rules import SENTENCES
from tuneflow_api.builds.errors import BUILD_ERRORS
from tuneflow_api.builds.estimate import EXPLAIN
from tuneflow_api.builds.export import TOO_FEW
from tuneflow_api.estimator import service as estimator
from tuneflow_api.estimator.catalog import MODELS
from tuneflow_api.hf_repos import BAD_NAME, NOT_MADE_HERE, TAKEN_HERE, TOKEN_REFUSED, UNREACHABLE
from tuneflow_api.routers import build_examples, builds
from tuneflow_api.routers import workflows as workflow_routes
from tuneflow_api.runs import create
from tuneflow_api.runs.errors import ERRORS, describe
from tuneflow_api.workflows import assistant, check, compile, validate
from tuneflow_api.workflows.registry import NODE_TYPES, TEMPLATES

LIST = Path(__file__).resolve().parents[2] / "web" / "tests" / "fixtures" / "server-strings.json"


A, B = 1111.11, 2222.22  # sample amounts, replaced by placeholders below


def template(sentence: str, **names: str) -> str:
    """`sentence` with each sample value (as printed) replaced by its {name}."""
    for name, sample in names.items():
        assert sample in sentence, (sample, sentence)
        sentence = sentence.replace(sample, "{" + name + "}")
    return sentence


def project_sentences() -> list[str]:
    """What a project check (problems, fixes, step summaries) and project Start can say."""
    out = [check.NO_VAST, check.NO_HF_TOKEN, check.DATASET_GONE, check.NEEDS_PAIRS, check.BUDGET_USED_UP,
           compile.PICK_DATASET, compile.TYPE_REPO, compile.UNKNOWN_MODEL, compile.BAD_ADVANCED,
           validate.BROKEN, validate.UNKNOWN_SETTING, validate.WRONG_KIND, validate.BAD_LINE,
           workflow_routes.NOT_FOUND, workflow_routes.NO_PRICE,
           create.NO_DESTINATION, create.HF_NOT_SET_UP, create.WORKER_DOWN, create.DATASET_NOT_FOUND,
           create.MODEL_NOT_OFFERED, BAD_NAME, NOT_MADE_HERE, TAKEN_HERE, TOKEN_REFUSED, UNREACHABLE,
           estimator.UNKNOWN_DATASET, estimator.UNKNOWN_MODEL, estimator.VAST_UNREACHABLE,
           *(describe(code).message for code in ("vast_not_connected", "no_gpu_available", *estimator.VAST_ERROR_CODES.values())),
           # Fix labels
           "Learn facts & answers instead", "Use “Quick”", f"Use the “{check.SMALLEST.label}” brain",
           template(f"Use {create.money(A)}", usd="1,111.11"),
           template(f"Allow up to {create.money(A)}", usd="1,111.11"),
           # Money and numbers
           template(workflow_routes.price_rose_message(A), usd="1,111.11"),
           template(check.over_team_limit_message(A), cap="1,111.11"),
           template(create.over_run_limit_message(A), cap="1,111.11"),
           template(create.over_budget_left_message(A, B), spend="1,111.11", free="2,222.22"),
           "Using a cheaper interruptible computer saves about ${usd} compared to a regular one.",
           # Step summaries
           template(f"{1111:,} examples", n="1,111"),
           template(f"RTX 4090, up to {create.money(A)}", gpu="RTX 4090", usd="1,111.11")]
    for fix in ("Pick a smaller brain to make it cheaper.", "A quicker training costs less.",
                "Let it spend a little more.", "Ask your admin to raise the limit."):
        out.append(template(check.over_budget_message(A, B, fix), high="1,111.11", cap="2,222.22"))
    for m in MODELS:
        out.append(f"Auto: {m.label}")
    for t in NODE_TYPES:
        out += [compile.missing_message(t.label), compile.duplicate_message(t.label),
                compile.not_connected_message(t.label), f"Add “{t.label}”"]
        for f in t.fields:
            if f.options is not None:
                out.append(f"Pick one of the offered choices for “{f.label}”.")
            if f.kind in ("number", "money") and (f.min is not None or f.max is not None):
                out.append(compile._range_message(f))
            if f.key == "lora_rank":
                out.append(f"“{f.label}” must be a whole number.")
    return list(dict.fromkeys(out))


def registry_text() -> list[str]:
    """Step, field, option and goal words from GET /api/node-types, GET /api/templates and GET /api/models."""
    out: list[str] = []
    for t in NODE_TYPES:
        out += [t.label, t.help]
        for f in t.fields:
            out += [f.label, f.help, f.placeholder, f.unit]
            for o in f.options or []:
                out += [o.label, o.hint]
    for tpl in TEMPLATES:
        out += [tpl.label, tpl.hint]
    for m in MODELS:
        out += [m.label, m.hint]
    return list(dict.fromkeys(s for s in out if s))


def assistant_sentences() -> list[str]:
    """What the AI helper says on its own: its errors, why an edit was dropped, and the demo helper's replies.
    (The connected AI's own replies are free text, in the person's language.)"""
    a = assistant
    out = [*a.ASSISTANT_ERRORS.values(),
           a.DROP_UNKNOWN_STEP, a.DROP_NOT_ON_STEP, a.DROP_NOT_ALLOWED, a.DROP_ONLY_ONE, a.DROP_NOT_YOUR_FILE,
           a.DROP_BAD_NAME, a.DROP_BROKEN, a.DROP_EMPTY,
           template(a.drop_over_limit(A), cap="1,111.11"), template(a.dropped_note(1111), n="1111"),
           a.DEMO_CHEAPER, a.DEMO_FASTER, a.DEMO_BETTER, a.DEMO_HF, a.DEMO_HF_NAME, a.DEMO_LAPTOP, a.DEMO_RENAME,
           a.DEMO_HELP, template(a.demo_spend_reply(A), usd="1,111.11"),
           a.demo_draft_reply("{goal}")]
    return list(dict.fromkeys(out))


def server_strings() -> dict[str, list[str]]:
    routes = [build_examples.NOT_FOUND, build_examples.EXAMPLE_NOT_FOUND, build_examples.NO_TEXT,
              build_examples.BUSY, build_examples.NOT_REVIEWING, build_examples.BAD_TURNS,
              build_examples.WORKER_DOWN, builds.NOT_FOUND, builds.SOURCE_NOT_FOUND, builds.LOCKED, builds.BUSY_DELETE, TOO_FEW]
    return {
        "build_errors": list(BUILD_ERRORS.values()),
        "estimate_explanations": list(EXPLAIN.values()),
        "build_routes": sorted(set(routes)),
        "autopilot": list(SENTENCES.values()),
        "projects": project_sentences(),
        "canvas_registry": registry_text(),
        "assistant": assistant_sentences(),
        "run_failures": list(dict.fromkeys(s for pair in ERRORS.values() for s in pair)),
    }


def test_the_list_for_the_web_is_up_to_date():
    current = json.dumps(server_strings(), indent=2, ensure_ascii=False) + "\n"
    if os.environ.get("TF_WRITE_SERVER_STRINGS"):
        LIST.write_text(current, encoding="utf-8")
    assert LIST.read_text(encoding="utf-8") == current, (
        "The sentences changed: run TF_WRITE_SERVER_STRINGS=1 uv run pytest tests/test_server_strings.py, then "
        "add their Khmer to apps/web/lib/i18n/km-builds.ts (or km-autopilot.ts)")
