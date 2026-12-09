"""Builds (a training set being made from someone's files) and their sources: uploaded files and web pages.

Members see only their own builds; admins see all. Reading text out of a source runs after the response,
in a worker thread, and moves the build draft -> extracting -> ready. Generation and review live in
other routes (Task 3); this module only reads sources and cuts them into chunks."""

import json
import logging
import re
import secrets
import shutil
import time
from datetime import UTC
from pathlib import Path
from typing import BinaryIO

from fastapi import (
    APIRouter,
    BackgroundTasks,
    FastAPI,
    HTTPException,
    Request,
    Response,
    UploadFile,
)
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from tuneflow_api.auth import CurrentUser, DbSession
from tuneflow_api.builds.errors import BUILD_ERRORS
from tuneflow_api.builds.schemas import (
    ALLOWED_EXTENSIONS,
    MAX_SOURCE_BYTES,
    BuildOut,
    NewBuild,
    SourceOut,
    UrlSource,
)
from tuneflow_api.builds.views import build_out, source_out
from tuneflow_api.ingest.chunk import chunk
from tuneflow_api.ingest.extract import IngestError, extract_text
from tuneflow_api.ingest.url_fetch import fetch_url
from tuneflow_api.models import (
    BuildBudgetHold,
    BuildChunk,
    BuildExample,
    BuildSource,
    DatasetBuild,
    User,
)

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/builds", tags=["builds"])

MAX_BYTES = MAX_SOURCE_BYTES
MULTIPART_SLACK = 64 * 1024  # the web sends one file per request; the multipart wrapping around it is small
_UPLOAD_PATH = re.compile(r"^/api/builds/[^/]+/sources$")
MAX_FILES_PER_UPLOAD = 100
COPY_CHUNK = 1024 * 1024
STUCK_AFTER_S = 120  # a source still "reading" this long after its reader stopped (e.g. a restart) is retried
CHANGEABLE = ("draft", "extracting", "ready", "failed")  # files can be added or removed in these states
NOT_FOUND = "That set of examples could not be found."
SOURCE_NOT_FOUND = "That file could not be found. It may have been removed already."
LOCKED = "Files can't be added or removed while examples are being made or checked."
TOO_MANY = f"Add up to {MAX_FILES_PER_UPLOAD} files at a time."
BUSY_DELETE = "Examples are being made for this set right now. Wait until they are finished, then delete it."

_in_flight: set[str] = set()  # source ids being read by this process


def _visible_build(db: Session, user: User, build_id: str) -> DatasetBuild:
    b = db.get(DatasetBuild, build_id)
    if b is None or (user.role != "admin" and b.user_id != user.id):
        raise HTTPException(404, NOT_FOUND)
    return b


def _changeable(b: DatasetBuild) -> None:
    if b.status not in CHANGEABLE:
        raise HTTPException(409, LOCKED)


def _folder(app: FastAPI, build_id: str) -> Path:
    return Path(app.state.data_dir) / "builds" / build_id


def _settle_status(db: Session, b: DatasetBuild) -> None:
    """draft (no readable files) / extracting (some still being read) / ready (text to make examples from)."""
    if b.status not in CHANGEABLE:
        return
    statuses = set(db.scalars(select(BuildSource.status).where(BuildSource.build_id == b.id)).all())
    new = "extracting" if statuses & {"pending", "extracting"} else "ready" if "ready" in statuses else "draft"
    if b.status == "failed" and new == b.status:
        return
    if b.status == "failed":  # files changed after making examples failed: start fresh
        b.error_code, b.error_detail, b.progress = None, None, None
    b.status = new


# --- reading text (background) ----------------------------------------------------------------------


def _fail(source: BuildSource, code: str, n_pages: int | None = None) -> None:
    source.status, source.error, source.n_chars, source.n_pages = "failed", BUILD_ERRORS[code], 0, n_pages


def _read_source(app: FastAPI, source_id: str) -> None:
    """Extract and chunk one stored source. Blocking: runs in a worker thread with its own session."""
    with app.state.session_factory() as db:
        source = db.get(BuildSource, source_id)
        if source is None or source.path is None:
            return
        source.status = "extracting"
        path, kind, name = Path(source.path), source.kind, source.name
        db.commit()
    try:
        extracted = extract_text(path, name if kind == "file" else f"page{path.suffix}")
        pieces = chunk(extracted.sections)
        failure: IngestError | None = None if pieces else IngestError("no_text_found")
    except IngestError as exc:
        extracted, pieces, failure = None, [], exc
    except Exception:  # a reader library crashed on an odd file: this file fails, the others carry on
        log.exception("reading source %s failed", source_id)
        extracted, pieces, failure = None, [], IngestError("no_text_found")
    with app.state.session_factory() as db:
        source = db.get(BuildSource, source_id)
        if source is None:  # removed while it was being read
            return
        db.execute(delete(BuildChunk).where(BuildChunk.source_id == source_id))
        if failure is not None:
            _fail(source, failure.code, failure.n_pages)
            if failure.detail:
                log.info("source %s: %s (%s)", source_id, failure.code, failure.detail)
        else:
            assert extracted is not None
            db.add_all(BuildChunk(build_id=source.build_id, source_id=source_id, idx=i,
                                  heading=c.heading[:500] if c.heading else None, text=c.text, n_tokens=c.n_tokens)
                       for i, c in enumerate(pieces))
            source.status, source.error = "ready", None
            source.n_chars, source.n_pages = len(extracted.text), extracted.n_pages
        build = db.get(DatasetBuild, source.build_id)
        if build is not None:
            _settle_status(db, build)
        db.commit()


async def _read_sources(app: FastAPI, source_ids: list[str]) -> None:
    for sid in source_ids:
        _in_flight.add(sid)
        try:
            await run_in_threadpool(_read_source, app, sid)
        finally:
            _in_flight.discard(sid)


def _record_fetch_failure(app: FastAPI, source_id: str, code: str) -> None:
    with app.state.session_factory() as db:
        source = db.get(BuildSource, source_id)
        if source is None:
            return
        _fail(source, code)
        build = db.get(DatasetBuild, source.build_id)
        if build is not None:
            _settle_status(db, build)
        db.commit()


def _store_page(app: FastAPI, source_id: str, ext: str, body: bytes) -> bool:
    with app.state.session_factory() as db:
        source = db.get(BuildSource, source_id)
        if source is None:
            return False
        path = _folder(app, source.build_id) / f"{source_id}{ext}"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        source.path = str(path)
        db.commit()
        return True


async def _read_url(app: FastAPI, source_id: str, url: str) -> None:
    _in_flight.add(source_id)
    try:
        try:
            page = await fetch_url(url)
        except IngestError as exc:
            log.info("url source %s: %s (%s)", source_id, exc.code, exc.detail)
            await run_in_threadpool(_record_fetch_failure, app, source_id, exc.code)
            return
        except Exception:
            log.exception("fetching url source %s failed", source_id)
            await run_in_threadpool(_record_fetch_failure, app, source_id, "url_unreachable")
            return
        if await run_in_threadpool(_store_page, app, source_id, page.ext, page.body):
            await run_in_threadpool(_read_source, app, source_id)
    finally:
        _in_flight.discard(source_id)


def _retry_stuck(app: FastAPI, db: Session, b: DatasetBuild, tasks: BackgroundTasks) -> None:
    """Sources left "reading" by a reader that is gone (the server restarted) are read again."""
    now = time.time()
    for s in db.scalars(select(BuildSource).where(BuildSource.build_id == b.id,
                                                  BuildSource.status.in_(("pending", "extracting")))).all():
        created = s.created_at.replace(tzinfo=s.created_at.tzinfo or UTC).timestamp() if s.created_at else now
        if s.id in _in_flight or now - created < STUCK_AFTER_S:
            continue
        _in_flight.add(s.id)  # claimed now; the task below releases it
        if s.kind == "url" and s.path is None:
            tasks.add_task(_read_url, app, s.id, s.name)
        else:
            tasks.add_task(_read_sources, app, [s.id])


# --- upload size limit -----------------------------------------------------------------------------


class _UploadLimit:
    """Cut off a file upload to a build once it is bigger than one file may be, before the form is parsed
    (which would otherwise store the whole body first, before sign-in is even checked). A declared
    Content-Length over the limit is refused at once; a body without one (chunked) is counted as it arrives
    and cut off at the limit. Either way the answer is the plain file_too_big sentence (413)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST" or not _UPLOAD_PATH.match(scope["path"]):
            await self.app(scope, receive, send)
            return
        limit = MAX_BYTES + MULTIPART_SLACK
        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > limit:
            await _too_big(send)
            return
        received, too_big, started = 0, False, False

        async def counted():
            nonlocal received, too_big
            if too_big:
                return {"type": "http.disconnect"}
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    too_big = True
                    return {"type": "http.disconnect"}  # the route stops reading; nothing more is stored
            return message

        async def guarded(message):
            nonlocal started
            if too_big and not started:
                return  # the route's own answer to the cut-off body is replaced by ours below
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, counted, guarded)
        except Exception:
            if not too_big:
                raise
        if too_big and not started:
            await _too_big(send)


async def _too_big(send) -> None:
    body = json.dumps({"detail": BUILD_ERRORS["file_too_big"]}).encode()
    await send({"type": "http.response.start", "status": 413,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})


def install_upload_limit(app: FastAPI) -> None:
    app.add_middleware(_UploadLimit)


# --- routes -----------------------------------------------------------------------------------------


@router.post("", status_code=201, response_model=BuildOut)
def create_build(body: NewBuild, user: CurrentUser, db: DbSession):
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "Give your examples a name.")
    b = DatasetBuild(id="bld_" + secrets.token_hex(8), user_id=user.id, name=name, goal=body.goal, status="draft")
    db.add(b)
    db.commit()
    return build_out(db, b, is_admin=user.role == "admin")


@router.get("", response_model=list[BuildOut])
def list_builds(user: CurrentUser, db: DbSession):
    q = select(DatasetBuild).order_by(DatasetBuild.created_at.desc())
    if user.role != "admin":
        q = q.where(DatasetBuild.user_id == user.id)
    is_admin = user.role == "admin"
    return [build_out(db, b, is_admin=is_admin) for b in db.scalars(q).all()]


@router.get("/{build_id}", response_model=BuildOut)
def get_build(build_id: str, request: Request, tasks: BackgroundTasks, user: CurrentUser, db: DbSession):
    b = _visible_build(db, user, build_id)
    _retry_stuck(request.app, db, b, tasks)
    return build_out(db, b, is_admin=user.role == "admin")


@router.delete("/{build_id}", status_code=204)
async def delete_build(build_id: str, request: Request, user: CurrentUser, db: DbSession):
    b = _visible_build(db, user, build_id)
    if b.status == "generating":  # its spend is still coming in; a stuck build is freed by the worker's cron
        raise HTTPException(409, BUSY_DELETE)
    # What it already cost stays in the llm_spend ledger; only the hold on the budget goes.
    db.execute(delete(BuildBudgetHold).where(BuildBudgetHold.build_id == b.id))
    db.execute(delete(BuildExample).where(BuildExample.build_id == b.id))
    db.execute(delete(BuildChunk).where(BuildChunk.build_id == b.id))
    db.execute(delete(BuildSource).where(BuildSource.build_id == b.id))
    db.delete(b)
    db.commit()
    await run_in_threadpool(shutil.rmtree, _folder(request.app, build_id), True)
    return Response(status_code=204)


class _TooBig(Exception):
    pass


def _save_upload(src: BinaryIO, dest: Path, limit: int) -> None:
    size = 0
    try:
        with dest.open("wb") as out:
            while part := src.read(COPY_CHUNK):
                size += len(part)
                if size > limit:
                    raise _TooBig
                out.write(part)
    except BaseException:
        dest.unlink(missing_ok=True)
        raise


@router.post("/{build_id}/sources", status_code=201, response_model=list[SourceOut])
async def add_files(build_id: str, files: list[UploadFile], request: Request, tasks: BackgroundTasks,
                    user: CurrentUser, db: DbSession):
    b = _visible_build(db, user, build_id)
    _changeable(b)
    if len(files) > MAX_FILES_PER_UPLOAD:
        raise HTTPException(400, TOO_MANY)
    folder = _folder(request.app, b.id)
    folder.mkdir(parents=True, exist_ok=True)
    added: list[BuildSource] = []
    for f in files:
        name = Path((f.filename or "").replace("\\", "/")).name[:500] or "file"
        ext = Path(name).suffix.lower()
        s = BuildSource(id="src_" + secrets.token_hex(8), build_id=b.id, kind="file", name=name, status="pending")
        if ext not in ALLOWED_EXTENSIONS:
            _fail(s, "unsupported_file")
        else:
            dest = folder / f"{s.id}{ext}"  # a random name: the person's file name never touches the disk
            try:
                await run_in_threadpool(_save_upload, f.file, dest, MAX_BYTES)
                s.path = str(dest)
            except _TooBig:
                _fail(s, "file_too_big")
        added.append(s)
    db.add_all(added)
    _settle_status(db, b)
    db.commit()
    pending = [s.id for s in added if s.status == "pending"]
    if pending:
        _in_flight.update(pending)
        tasks.add_task(_read_sources, request.app, pending)
    return [source_out(s) for s in added]


@router.post("/{build_id}/sources/url", status_code=201, response_model=SourceOut)
def add_url(build_id: str, body: UrlSource, request: Request, tasks: BackgroundTasks, user: CurrentUser,
            db: DbSession):
    b = _visible_build(db, user, build_id)
    _changeable(b)
    url = body.url.strip()
    s = BuildSource(id="src_" + secrets.token_hex(8), build_id=b.id, kind="url", name=url[:500], status="pending")
    db.add(s)
    _settle_status(db, b)
    db.commit()
    _in_flight.add(s.id)
    tasks.add_task(_read_url, request.app, s.id, url)
    return source_out(s)


@router.delete("/{build_id}/sources/{source_id}", status_code=204)
async def remove_source(build_id: str, source_id: str, user: CurrentUser, db: DbSession):
    b = _visible_build(db, user, build_id)
    s = db.get(BuildSource, source_id)
    if s is None or s.build_id != b.id:
        raise HTTPException(404, SOURCE_NOT_FOUND)
    _changeable(b)
    chunk_ids = select(BuildChunk.id).where(BuildChunk.source_id == s.id)
    db.execute(update(BuildExample).where(BuildExample.chunk_id.in_(chunk_ids)).values(chunk_id=None))
    db.execute(delete(BuildChunk).where(BuildChunk.source_id == s.id))
    path = s.path
    db.delete(s)
    db.flush()
    _settle_status(db, b)
    db.commit()
    if path:
        await run_in_threadpool(Path(path).unlink, True)
    return Response(status_code=204)
