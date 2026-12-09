"""Upload a ready-made training file (JSONL). The row rules match the runner's prepare_data stage, so a
file accepted here does not fail later with bad_data on a rented (paid) GPU."""

import json
import os
import secrets
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request, UploadFile

from tuneflow_api.auth import CurrentUser, DbSession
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


def _chat(obj: dict[str, Any]) -> int:
    if "messages" in obj:
        key, role_key, content_key, roles = "messages", "role", "content", None
    else:
        key, role_key, content_key, roles = "conversations", "from", "value", SHAREGPT_ROLES
    turns = obj[key]
    if not isinstance(turns, list) or not turns:
        raise BadRow(f'"{key}" must be a list of messages')
    chars, has_reply = 0, False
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
        chars += len(content)
        has_reply = has_reply or (role == "assistant" and bool(content.strip()))
    if not has_reply:
        raise BadRow("the conversation has no assistant reply")
    return chars


def _instruction(obj: dict[str, Any]) -> int:
    return sum(len(_text(obj, k, required=k != "input")) for k in ("instruction", "input", "output"))


def _preference(obj: dict[str, Any]) -> int:
    return sum(len(_text(obj, k)) for k in ("prompt", "chosen", "rejected"))


def _plain(obj: dict[str, Any]) -> int:
    return len(_text(obj, "text"))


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
    """(format, examples, characters of text). Raises BadRow with the 1-based line number in front."""
    fmt: str | None = None
    n, chars = 0, 0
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
                chars += CHECKERS[fmt](obj)
            except BadRow as exc:
                raise BadRow(
                    f"Line {lineno} has a problem: {exc}. Every line must look like the first one ({fmt} format)."
                ) from None
            n += 1
    if fmt is None or n == 0:
        raise BadRow("The file is empty. Upload a file with at least one example, one per line.")
    return fmt, n, chars


@router.post("", status_code=201, response_model=DatasetOut)
async def upload_dataset(file: UploadFile, request: Request, user: CurrentUser, db: DbSession):
    folder = Path(request.app.state.data_dir) / "datasets"
    folder.mkdir(parents=True, exist_ok=True)
    ds_id = "ds_" + secrets.token_hex(8)
    final = folder / f"{ds_id}.jsonl"
    tmp = folder / f".{ds_id}.upload"
    try:
        size = 0
        with tmp.open("wb") as out:
            while chunk := await file.read(CHUNK):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise HTTPException(400, "The file is bigger than 200 MB. Upload a smaller file.")
                out.write(chunk)
        try:
            fmt, n_examples, chars = check_lines(tmp)
        except BadRow as exc:
            raise HTTPException(400, str(exc)) from None
        os.replace(tmp, final)
    finally:
        tmp.unlink(missing_ok=True)

    name = Path(file.filename or "data.jsonl").name[:255] or "data.jsonl"
    ds = Dataset(id=ds_id, user_id=user.id, filename=name, path=str(final), format=fmt,
                 n_examples=n_examples, n_tokens=max(1, chars // 4))
    db.add(ds)
    db.commit()
    return DatasetOut(id=ds.id, filename=ds.filename, format=fmt, n_examples=n_examples, n_tokens=ds.n_tokens)
