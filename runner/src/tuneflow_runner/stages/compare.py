"""compare: answer held-out questions with the base model and the tuned model.

Writes compare.json as [{"question", "before", "after"}] for the side-by-side view.
"""

from __future__ import annotations

import json

from tuneflow_runner.download import download
from tuneflow_runner.interfaces import RunContext, RunnerError
from tuneflow_runner.stages.prepare_data import read_jsonl_objects

MAX_QUESTIONS = 50  # keeps generation time (and GPU rent) bounded


def compare(ctx: RunContext) -> None:
    url = ctx.spec.post.compare_questions_url
    if not url:
        return
    if ctx.engine is None:
        raise RunnerError("unknown", "compare ran before a model was trained (no engine)")

    path = download(url, ctx.workdir / "compare" / "questions.jsonl")
    questions = _read_questions(path)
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


def _read_questions(path) -> list[str]:
    questions = []
    for lineno, obj in read_jsonl_objects(path):
        q = obj.get("question")
        if not isinstance(q, str) or not q.strip():
            raise RunnerError("bad_data", f"questions line {lineno}: missing 'question' text")
        questions.append(q)
    if not questions:
        raise RunnerError("bad_data", "the comparison questions file is empty")
    return questions
