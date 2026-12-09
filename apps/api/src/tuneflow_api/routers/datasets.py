"""Upload a ready-made training file (JSONL). The row rules match the runner's prepare_data stage, so a
file accepted here does not fail later with bad_data on a rented (paid) GPU."""

import json
import os
import secrets
from pathlib import Path
from typing import Any, BinaryIO

from fastapi import APIRouter, FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from tuneflow_api.auth import CurrentUser, DbSession
from tuneflow_api.estimator import count_tokens
from tuneflow_api.models import Dataset
from tuneflow_api.runs.schemas import DatasetOut

router = APIRouter(prefix="/api/datasets", tags=["datasets"])

MAX_BYTES = 200 * 1024 * 1024
CHUNK = 1024 * 1024
ROLES = ("system", "user", "assistant", "tool")
SHAREGPT_ROLES = {
    "system": "system", "human": "user", "user": "user", "gpt": "assistant", "assistant": "assistant",
    "chatgpt": "assistant", "bard": "assistant", "model": "assistant", "tool": "tool",
    "function_response": "tool", "observation": "tool",
}
FORMAT_HELP = (
    "Each line must be one example: a conversation (\"messages\"), an instruction with an answer "
    "(\"instruction\" and \"output\"), a preference pair (\"prompt\", \"chosen\", \"rejected\") or plain "
    "\"text\"."
)


class BadRow(ValueError):
    pass


def _text(obj: dict[str, Any], key: str, *, required: bool = True) -> str:
    value = obj.get(key)
    if value is None:
        if required:
            raise BadRow(f'it is missing "{key}"')
        return ""
    if not isinstance(value, str):
        raise BadRow(f'"{key}" must be text')
    if required and not value.strip():
        raise BadRow(f'"{key}" is empty')
    return value


def _chat(obj: dict[str, Any]) -> float:
    if "messages" in obj:
        key, role_key, content_key, roles = "messages", "role", "content", None
    else:
        key, role_key, content_key, roles = "conversations", "from", "value", SHAREGPT_ROLES
    turns = obj[key]
    if not isinstance(turns, list) or not turns:
        raise BadRow(f'"{key}" must be a list of messages')
    tokens, has_reply = 0.0, False
    for i, turn in enumerate(turns, start=1):
        if not isinstance(turn, dict):
            raise BadRow(f"message {i} is not an object")
        role = turn.get(role_key)
        if not isinstance(role, str):
            raise BadRow(f'message {i} is missing "{role_key}"')
        role = roles.get(role.lower()) if roles else role
        if role not in ROLES:
            raise BadRow(f'message {i} has an unknown "{role_key}"')
        content = turn.get(content_key)
        if not isinstance(content, str):
            raise BadRow(f'message {i} "{content_key}" must be text')
        tokens += count_tokens(content)
        has_reply = has_reply or (role == "assistant" and bool(content.strip()))
    if not has_reply:
        raise BadRow("the conversation has no assistant reply")
    return tokens


def _instruction(obj: dict[str, Any]) -> float:
    return sum(count_tokens(_text(obj, k, required=k != "input")) for k in ("instruction", "input", "output"))


def _preference(obj: dict[str, Any]) -> float:
    return sum(count_tokens(_text(obj, k)) for k in ("prompt", "chosen", "rejected"))


def _plain(obj: dict[str, Any]) -> float:
    return count_tokens(_text(obj, "text"))


CHECKERS = {"chat": _chat, "instruction": _instruction, "preference": _preference, "text": _plain}


def detect_format(obj: dict[str, Any]) -> str | None:
    if "messages" in obj or "conversations" in obj:
        return "chat"
    if "chosen" in obj or "rejected" in obj:
        return "preference"
    if "instruction" in obj:
        return "instruction"
    if "text" in obj:
        return "text"
    return None


def check_lines(path: Path) -> tuple[str, int, int]:
    """(format, examples, rough tokens of text: estimator.count_tokens). Raises BadRow with the 1-based line number in front."""
    fmt: str | None = None
    n, tokens = 0, 0.0
    with path.open("r", encoding="utf-8-sig", errors="strict") as fh:
        lineno = 0
        while True:
            lineno += 1
            try:
                line = fh.readline()
            except UnicodeDecodeError:
                raise BadRow(f"Line {lineno} is not readable text. Save the file as UTF-8 and try again.") from None
            if not line:
                break
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                raise BadRow(f"Line {lineno} is not valid JSON. {FORMAT_HELP}") from None
            if not isinstance(obj, dict):
                raise BadRow(f"Line {lineno} is not a JSON object. {FORMAT_HELP}")
            if fmt is None:
                fmt = detect_format(obj)
                if fmt is None:
                    raise BadRow(f"Line {lineno} is not in a format we know. {FORMAT_HELP}")
            try:
                tokens += CHECKERS[fmt](obj)
            except BadRow as exc:
                raise BadRow(
                    f"Line {lineno} has a problem: {exc}. Every line must look like the first one ({fmt} format)."
                ) from None
            n += 1
    if fmt is None or n == 0:
        raise BadRow("The file is empty. Upload a file with at least one example, one per line.")
    return fmt, n, max(1, round(tokens))


MULTIPART_SLACK = 64 * 1024  # the multipart wrapping around the file is small
TOO_BIG = "The file is bigger than 200 MB. Upload a smaller file."


class TooBig(Exception):
    pass


def _save_and_check(src: BinaryIO, tmp: Path, final: Path) -> tuple[str, int, int]:  # (format, examples, tokens)
    """Copy the upload to disk with a running size limit, check every line, then move it into place.
    Blocking work (up to 200 MB of disk and JSON): the route runs it in a worker thread."""
    size = 0
    with tmp.open("wb") as out:
        while chunk := src.read(CHUNK):
            size += len(chunk)
            if size > MAX_BYTES:
                raise TooBig
            out.write(chunk)
    fmt, n_examples, n_tokens = check_lines(tmp)
    os.replace(tmp, final)
    return fmt, n_examples, n_tokens


def install_upload_limit(app: FastAPI) -> None:
    """Refuse an upload that says it is too big before its body is read (the form is parsed, and so the
    whole file received, before the route runs). The route also counts while copying, in case it lies."""

    @app.middleware("http")
    async def _limit(request: Request, call_next):
        declared = request.headers.get("content-length", "")
        if (request.method == "POST" and request.url.path == router.prefix and declared.isdigit()
                and int(declared) > MAX_BYTES + MULTIPART_SLACK):
            return JSONResponse(status_code=413, content={"detail": TOO_BIG})
        return await call_next(request)


@router.post("", status_code=201, response_model=DatasetOut)
async def upload_dataset(file: UploadFile, request: Request, user: CurrentUser, db: DbSession):
    folder = Path(request.app.state.data_dir) / "datasets"
    folder.mkdir(parents=True, exist_ok=True)
    ds_id = "ds_" + secrets.token_hex(8)
    final = folder / f"{ds_id}.jsonl"
    tmp = folder / f".{ds_id}.upload"
    try:
        fmt, n_examples, n_tokens = await run_in_threadpool(_save_and_check, file.file, tmp, final)
    except TooBig:
        raise HTTPException(413, TOO_BIG) from None
    except BadRow as exc:
        raise HTTPException(400, str(exc)) from None
    finally:
        tmp.unlink(missing_ok=True)

    name = Path(file.filename or "data.jsonl").name[:255] or "data.jsonl"
    ds = Dataset(id=ds_id, user_id=user.id, filename=name, path=str(final), format=fmt,
                 n_examples=n_examples, n_tokens=n_tokens)
    db.add(ds)
    db.commit()
    return DatasetOut(id=ds.id, filename=ds.filename, format=fmt, n_examples=n_examples, n_tokens=ds.n_tokens)


def _out(ds: Dataset) -> DatasetOut:
    return DatasetOut(id=ds.id, filename=ds.filename, format=ds.format, n_examples=ds.n_examples,
                      n_tokens=ds.n_tokens)


@router.get("", response_model=list[DatasetOut])
def list_datasets(user: CurrentUser, db: DbSession):
    """The person's own training files, newest first (the canvas's "Your training data" picker). Admins too see
    only their own: a training may only use its owner's files."""
    q = select(Dataset).where(Dataset.user_id == user.id).order_by(Dataset.created_at.desc())
    return [_out(ds) for ds in db.scalars(q)]


@router.get("/{dataset_id}", response_model=DatasetOut)
def get_dataset(dataset_id: str, user: CurrentUser, db: DbSession):
    """One training file, e.g. to show it as already chosen on the new-training form. Members see their own."""
    ds = db.get(Dataset, dataset_id)
    if ds is None or (user.role != "admin" and ds.user_id != user.id):
        raise HTTPException(404, "That training file could not be found. It may have been deleted.")
    return _out(ds)
