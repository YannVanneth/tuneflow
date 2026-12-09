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
from tuneflow_api.models import BuildExample, Dataset, DatasetBuild, Run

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


def _questions_lines(questions: list[str]) -> list[str]:
    return [json.dumps({"question": q}, ensure_ascii=False) for q in questions]


def _same_file(path: Path, lines: list[str]) -> bool:
    try:
        return path.read_text(encoding="utf-8") == "".join(line + "\n" for line in lines)
    except OSError:
        return False


def _reusable(db: Session, build: DatasetBuild, folder: Path, train_lines: list[str], q_lines: list[str]
              ) -> tuple[Dataset | None, bool]:
    """The dataset this build made last time, and whether it may be rewritten. Unchanged examples reuse it as
    is; changed ones rewrite it in place unless a training already used that file (then a new one is made)."""
    ds = db.get(Dataset, build.dataset_id) if build.dataset_id else None
    if ds is None:
        return None, False
    path = Path(ds.path)
    qpath = folder / f"{ds.id}.questions.jsonl"
    same_q = _same_file(qpath, q_lines) if q_lines else not qpath.exists() or qpath.read_text() == ""
    if _same_file(path, train_lines) and same_q:
        return ds, False
    used = db.scalar(select(Run.id).where(Run.dataset_id == ds.id).limit(1)) is not None
    return (None, False) if used else (ds, True)


def export_build(db: Session, build: DatasetBuild, data_dir: Path) -> Dataset:
    """Write the build's training file. Exporting again reuses the same dataset (GitHub issue #27)."""
    rows = db.scalars(select(BuildExample).where(BuildExample.build_id == build.id,
                                                 BuildExample.deleted.is_(False),
                                                 BuildExample.rating != -1).order_by(BuildExample.id)).all()
    train = [json.loads(r.messages_json) for r in rows if not r.is_test]
    tests = [json.loads(r.messages_json) for r in rows if r.is_test]
    if len(train) < MIN_EXAMPLES:
        raise TooFewExamples(len(train))
    questions = [q for q in (next((m["content"] for m in msgs if m["role"] == "user"), None) for msgs in tests) if q]
    train_lines = [json.dumps({"messages": m}, ensure_ascii=False) for m in train]
    q_lines = _questions_lines(questions)
    n_tokens = max(1, round(sum(count_tokens(m["content"]) for msgs in train for m in msgs)))

    folder = Path(data_dir) / "datasets"
    folder.mkdir(parents=True, exist_ok=True)
    ds, rewrite = _reusable(db, build, folder, train_lines, q_lines)
    if ds is not None and not rewrite:
        return ds
    if ds is None:
        ds_id = "ds_" + secrets.token_hex(8)
        ds = Dataset(id=ds_id, user_id=build.user_id, filename=_filename(build.name),
                     path=str(folder / f"{ds_id}.jsonl"), format="chat", n_examples=0, n_tokens=0)
        db.add(ds)
    _write(Path(ds.path), train_lines)
    qpath = folder / f"{ds.id}.questions.jsonl"
    if q_lines:
        _write(qpath, q_lines)
    else:
        qpath.unlink(missing_ok=True)
    ds.n_examples, ds.n_tokens = len(train), n_tokens
    db.flush()
    build.dataset_id = ds.id
    db.commit()
    return ds
