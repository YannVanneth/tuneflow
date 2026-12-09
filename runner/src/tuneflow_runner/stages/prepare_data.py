"""prepare_data: download the dataset, check every line, write canonical train/eval JSONL.

Runs before any model is loaded, so a malformed file fails fast (`bad_data`, naming the first
bad line) without paying for a model download. The comparison questions file is fetched and
checked here too, for the same reason. Error details name line numbers and column
names only, never row contents.
"""

from __future__ import annotations

import json
import random
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from tuneflow_runner.download import download
from tuneflow_runner.interfaces import DataFormat, PreparedData, RunContext, RunnerError

ROLES = ("system", "user", "assistant", "tool")
# ShareGPT "from" values -> chat roles.
SHAREGPT_ROLES = {
    "system": "system",
    "human": "user",
    "user": "user",
    "gpt": "assistant",
    "assistant": "assistant",
    "chatgpt": "assistant",
    "bard": "assistant",
    "model": "assistant",
    "tool": "tool",
    "function_response": "tool",
    "observation": "tool",
}


class _BadRow(ValueError):
    """Why one row is unusable; prepare_data adds the line number."""


def prepare_data(ctx: RunContext) -> None:
    data = ctx.spec.data
    data_dir = ctx.workdir / "data"
    raw = download(data.url, data_dir / "raw.jsonl")

    normalise = (
        _kto_or_preference
        if data.format == "preference" and ctx.spec.method.objective == "kto"
        else _NORMALISERS[data.format]
    )
    rows: list[dict[str, Any]] = []
    for lineno, obj in read_jsonl_objects(raw):
        try:
            rows.append(normalise(obj))
        except _BadRow as exc:
            raise RunnerError("bad_data", f"line {lineno}: {exc}") from None
    if not rows:
        raise RunnerError("bad_data", "the dataset file is empty (no examples)")

    train, held_out = _split(rows, data.eval_split, ctx.spec.train.seed)
    train_path = data_dir / "train.jsonl"
    _write_jsonl(train_path, train)
    eval_path = None
    if held_out:
        eval_path = data_dir / "eval.jsonl"
        _write_jsonl(eval_path, held_out)

    ctx.dataset = PreparedData(
        format=data.format,
        train_path=train_path,
        eval_path=eval_path,
        n_train=len(train),
        n_eval=len(held_out),
    )
    ctx.reporter.log(
        f"Prepared {len(rows)} {data.format} examples: "
        f"{len(train)} for training, {len(held_out)} held out for evaluation"
    )

    questions_url = ctx.spec.post.compare_questions_url
    if questions_url:
        path = download(questions_url, ctx.workdir / "compare" / "questions.jsonl")
        ctx.compare_questions = read_compare_questions(path)
        ctx.reporter.log(f"Read {len(ctx.compare_questions)} comparison questions")


def read_compare_questions(path: Path) -> list[str]:
    """The `question` of every line; a bad or empty file is bad_data."""
    questions = []
    for lineno, obj in read_jsonl_objects(path):
        q = obj.get("question")
        if not isinstance(q, str) or not q.strip():
            raise RunnerError("bad_data", f"questions line {lineno}: missing 'question' text")
        questions.append(q)
    if not questions:
        raise RunnerError("bad_data", "the comparison questions file is empty")
    return questions


def read_jsonl_objects(path: Path) -> Iterator[tuple[int, dict[str, Any]]]:
    """Yield (line number, object) for each non-blank line; bad JSON raises bad_data."""
    with path.open("r", encoding="utf-8-sig", errors="strict") as fh:
        lineno = 0
        while True:
            lineno += 1
            try:
                line = fh.readline()
            except UnicodeDecodeError:
                raise RunnerError("bad_data", f"line {lineno}: not valid UTF-8 text") from None
            if not line:
                return
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise RunnerError(
                    "bad_data", f"line {lineno}: not valid JSON ({exc.msg}, column {exc.colno})"
                ) from None
            if not isinstance(obj, dict):
                raise RunnerError(
                    "bad_data", f"line {lineno}: expected a JSON object, got {_kind(obj)}"
                )
            yield lineno, obj


def _split(
    rows: list[dict[str, Any]], eval_split: float, seed: int
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    n = len(rows)
    if n < 2 or eval_split <= 0:
        return rows, []
    n_eval = min(max(round(n * eval_split), 1), n - 1)
    order = list(range(n))
    random.Random(seed).shuffle(order)
    held = set(order[:n_eval])
    train = [r for i, r in enumerate(rows) if i not in held]
    held_out = [rows[i] for i in sorted(held)]
    return train, held_out


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


# --- per-format normalisers ------------------------------------------------------------


def _kind(value: Any) -> str:
    return {dict: "an object", list: "a list", str: "text", bool: "true/false"}.get(
        type(value), "a number" if isinstance(value, int | float) else "null"
    )


def _text(obj: dict[str, Any], key: str, *, required: bool = True) -> str | None:
    if key not in obj or obj[key] is None:
        if required:
            raise _BadRow(f"missing {key!r}")
        return None
    value = obj[key]
    if not isinstance(value, str):
        raise _BadRow(f"{key!r} must be text, got {_kind(value)}")
    if required and not value.strip():
        raise _BadRow(f"{key!r} is empty")
    return value


def _chat(obj: dict[str, Any]) -> dict[str, Any]:
    if "messages" in obj:
        key, role_key, content_key, roles = "messages", "role", "content", None
    elif "conversations" in obj:
        key, role_key, content_key, roles = "conversations", "from", "value", SHAREGPT_ROLES
    else:
        raise _BadRow("missing 'messages' (or ShareGPT 'conversations')")

    turns = obj[key]
    if not isinstance(turns, list) or not turns:
        raise _BadRow(f"{key!r} must be a non-empty list")
    messages = []
    for i, turn in enumerate(turns, start=1):
        where = f"{key}[{i}]"
        if not isinstance(turn, dict):
            raise _BadRow(f"{where} must be an object")
        role = turn.get(role_key)
        if not isinstance(role, str):
            raise _BadRow(f"{where} is missing {role_key!r}")
        role = roles.get(role.lower()) if roles else role
        if role not in ROLES:
            raise _BadRow(f"{where} has an unknown {role_key!r}")
        content = turn.get(content_key)
        if not isinstance(content, str):
            raise _BadRow(f"{where} {content_key!r} must be text")
        messages.append({"role": role, "content": content})
    if not any(m["role"] == "assistant" and m["content"].strip() for m in messages):
        raise _BadRow("conversation has no assistant reply")
    return {"messages": messages}


def _instruction(obj: dict[str, Any]) -> dict[str, Any]:
    instruction = _text(obj, "instruction")
    extra = _text(obj, "input", required=False)
    output = _text(obj, "output")
    prompt = f"{instruction}\n\n{extra}" if extra and extra.strip() else instruction
    return {
        "messages": [
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": output},
        ]
    }


def _preference(obj: dict[str, Any]) -> dict[str, Any]:
    return {key: _text(obj, key) for key in ("prompt", "chosen", "rejected")}


def _kto_or_preference(obj: dict[str, Any]) -> dict[str, Any]:
    """KTO accepts binary (prompt, completion, label) rows or preference pairs."""
    if "completion" in obj or "label" in obj:
        prompt = _text(obj, "prompt")
        completion = _text(obj, "completion")
        if "label" not in obj or obj["label"] is None:
            raise _BadRow("missing 'label'")
        label = obj["label"]
        if not isinstance(label, bool):
            raise _BadRow(f"'label' must be true/false, got {_kind(label)}")
        return {"prompt": prompt, "completion": completion, "label": label}
    return _preference(obj)


def _plain_text(obj: dict[str, Any]) -> dict[str, Any]:
    return {"text": _text(obj, "text")}


_NORMALISERS: dict[DataFormat, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "chat": _chat,
    "instruction": _instruction,
    "preference": _preference,
    "text": _plain_text,
}
