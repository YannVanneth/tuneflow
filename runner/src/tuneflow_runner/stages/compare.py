"""compare: answer held-out questions with the base model and the tuned model.

Writes compare.json as [{"question", "before", "after"}] for the side-by-side view.
"""

from __future__ import annotations

import json
import os

import httpx

from tuneflow_runner.download import download
from tuneflow_runner.interfaces import RunContext, RunnerError
from tuneflow_runner.redact import Redactor
from tuneflow_runner.stages.prepare_data import read_compare_questions

MAX_QUESTIONS = 50  # keeps generation time (and GPU rent) bounded
MAX_COMPARE_ROWS = 200
MAX_ANSWER_CHARS = 8_000
POST_TIMEOUT_S = 15.0


def compare_url(callback_url: str) -> str:
    """Derive `<callback base>/compare` from the JobSpec's callback URL (which ends with `/events`)."""
    base = callback_url.rstrip("/").removesuffix("/events")
    return f"{base}/compare"


def post_compare_rows(ctx: RunContext, rows: list[dict[str, str]]) -> bool:
    """Send compare rows to the API so they survive GPU teardown. Best-effort: never raises."""
    url = ctx.spec.callback.url
    token = os.environ.get(ctx.spec.callback.token_env, "")
    if not url or not token:
        return False

    redactor = getattr(ctx.reporter, "redactor", None) or Redactor.from_spec(ctx.spec)
    payload = [
        {
            "question": redactor(str(r["question"]))[:MAX_ANSWER_CHARS],
            "before": redactor(str(r["before"]))[:MAX_ANSWER_CHARS],
            "after": redactor(str(r["after"]))[:MAX_ANSWER_CHARS],
        }
        for r in rows[:MAX_COMPARE_ROWS]
    ]
    target = compare_url(url)
    try:
        resp = httpx.post(
            target,
            json={"rows": payload},
            headers={"Authorization": f"Bearer {token}"},
            timeout=POST_TIMEOUT_S,
        )
    except httpx.HTTPError as exc:
        ctx.reporter.log(
            f"Could not upload before/after answers ({type(exc).__name__})", level="warning"
        )
        return False
    if not resp.is_success:
        ctx.reporter.log(
            f"Could not upload before/after answers (HTTP {resp.status_code})", level="warning"
        )
        return False
    return True


def compare(ctx: RunContext) -> None:
    url = ctx.spec.post.compare_questions_url
    if not url:
        return
    if ctx.engine is None:
        raise RunnerError("unknown", "compare ran before a model was trained (no engine)")

    questions = ctx.compare_questions
    if questions is None:  # prepare_data normally reads and checks them before training
        questions = read_compare_questions(
            download(url, ctx.workdir / "compare" / "questions.jsonl")
        )
    if len(questions) > MAX_QUESTIONS:
        ctx.reporter.log(
            f"Comparing the first {MAX_QUESTIONS} of {len(questions)} questions", level="warning"
        )
        questions = questions[:MAX_QUESTIONS]

    before = ctx.engine.generate(ctx, questions, use_adapter=False)
    after = ctx.engine.generate(ctx, questions, use_adapter=True)
    if len(before) != len(questions) or len(after) != len(questions):
        raise RunnerError(
            "unknown",
            f"engine {ctx.engine.name!r} returned {len(before)}/{len(after)} answers "
            f"for {len(questions)} questions",
        )

    out = (ctx.workdir / "compare" / "compare.json").resolve()
    rows = [
        {"question": q, "before": b, "after": a}
        for q, b, a in zip(questions, before, after, strict=True)
    ]
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    ctx.compare_file = out
    ctx.reporter.artifact(
        "compare", out.as_uri(), size_bytes=out.stat().st_size, meta={"questions": len(rows)}
    )
    post_compare_rows(ctx, rows)

