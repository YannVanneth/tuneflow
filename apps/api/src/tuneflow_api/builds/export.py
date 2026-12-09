"""Turn reviewed examples into an M3 training file.

- `<data>/datasets/<id>.jsonl`: every kept example (not deleted, not a test question, not thumbs-down), one
  chat conversation per line, the same format an uploaded file has.
- `<data>/datasets/<id>.questions.jsonl`: the first question of each test example ({"question": ...}), for the
  before/after comparison. Written only when there are test questions.
"""

from __future__ import annotations

import json
import os
import re
import secrets
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from tuneflow_api.estimator import count_tokens
from tuneflow_api.models import BuildExample, Dataset, DatasetBuild

MIN_EXAMPLES = 10
TOO_FEW = ("Only {n} examples are ready to use. Training needs at least {min}: keep more examples (thumbs-down "
           "examples and test questions are not used for training), or make more.")


class TooFewExamples(Exception):
    def __init__(self, n: int):
        super().__init__(n)
        self.n = n

    def message(self) -> str:
        return TOO_FEW.format(n=self.n, min=MIN_EXAMPLES)


def _filename(name: str) -> str:
    base = re.sub(r"[^\w\- ]+", "", name).strip() or "examples"
    return f"{base[:80]}.jsonl"


def _write(path: Path, lines: list[str]) -> None:
    tmp = path.with_name("." + path.name + ".tmp")
    tmp.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
    os.replace(tmp, path)


def export_build(db: Session, build: DatasetBuild, data_dir: Path) -> Dataset:
    rows = db.scalars(select(BuildExample).where(BuildExample.build_id == build.id,
                                                 BuildExample.deleted.is_(False),
                                                 BuildExample.rating != -1).order_by(BuildExample.id)).all()
    train = [json.loads(r.messages_json) for r in rows if not r.is_test]
    tests = [json.loads(r.messages_json) for r in rows if r.is_test]
    if len(train) < MIN_EXAMPLES:
        raise TooFewExamples(len(train))
    questions = [next((m["content"] for m in msgs if m["role"] == "user"), None) for msgs in tests]

    folder = Path(data_dir) / "datasets"
    folder.mkdir(parents=True, exist_ok=True)
    ds_id = "ds_" + secrets.token_hex(8)
    _write(folder / f"{ds_id}.jsonl", [json.dumps({"messages": m}, ensure_ascii=False) for m in train])
    questions = [q for q in questions if q]
    if questions:
        _write(folder / f"{ds_id}.questions.jsonl",
               [json.dumps({"question": q}, ensure_ascii=False) for q in questions])
    n_tokens = max(1, round(sum(count_tokens(m["content"]) for msgs in train for m in msgs)))
    ds = Dataset(id=ds_id, user_id=build.user_id, filename=_filename(build.name), path=str(folder / f"{ds_id}.jsonl"),
                 format="chat", n_examples=len(train), n_tokens=n_tokens)
    db.add(ds)
    db.flush()
    build.dataset_id = ds_id
    db.commit()
    return ds
