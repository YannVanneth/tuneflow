"""gdrive: Google Drive v3 over httpx, with resumable uploads and an MD5 check per file.

Layout: <folder_id>/<run_id>/<file or folder>. The access token is short-lived and arrives in the
env var the JobSpec names; it is only ever put in the Authorization header.
"""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from pathlib import Path

import httpx

from tuneflow_runner.interfaces import RunContext, RunnerError
from tuneflow_runner.jobspec import GdriveOutput, Output
from tuneflow_runner.redact import Redactor
from tuneflow_runner.uploaders import require_env

FILES_URL = "https://www.googleapis.com/drive/v3/files"
UPLOAD_URL = "https://www.googleapis.com/upload/drive/v3/files"
FOLDER_MIME = "application/vnd.google-apps.folder"
CHUNK_SIZE = 32 * 256 * 1024  # 8 MiB; Drive wants a multiple of 256 KiB
MAX_CHUNK_RETRIES = 3
# Drive answering 308 without taking more bytes would otherwise loop forever on a paid GPU.
MAX_STALLED_ROUNDS = 5
RESUME_BACKOFF_S = 2.0


def _md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


ERROR_BODY_CHARS = 300


def _check(resp: httpx.Response, what: str, redact: Callable[[str], str]) -> httpx.Response:
    if resp.status_code >= 400:
        body = redact(resp.text)[:ERROR_BODY_CHARS]  # redact before cutting
        raise RunnerError(
            "upload_failed", f"Google Drive {what} returned {resp.status_code}: {body}"
        )
    return resp


class _Drive:
    def __init__(self, client: httpx.Client, redact: Callable[[str], str] = str):
        self.client = client
        self.redact = redact

    def _check(self, resp: httpx.Response, what: str) -> httpx.Response:
        return _check(resp, what, self.redact)

    def create_folder(self, name: str, parent: str) -> str:
        resp = self.client.post(
            FILES_URL,
            params={"supportsAllDrives": "true", "fields": "id"},
            json={"name": name, "mimeType": FOLDER_MIME, "parents": [parent]},
        )
        return self._check(resp, f"creating folder {name!r}").json()["id"]

    def upload_file(self, path: Path, parent: str) -> str:
        total = path.stat().st_size
        start = self.client.post(
            UPLOAD_URL,
            params={
                "uploadType": "resumable",
                "supportsAllDrives": "true",
                "fields": "id,md5Checksum",
            },
            headers={"X-Upload-Content-Length": str(total)},
            json={"name": path.name, "parents": [parent]},
        )
        session = self._check(start, f"starting upload of {path.name}").headers.get("Location")
        if not session:
            raise RunnerError(
                "upload_failed", f"Google Drive gave no upload session for {path.name}"
            )

        result = self._send(session, path, total)
        remote_md5 = result.get("md5Checksum")
        local_md5 = _md5(path)
        if remote_md5 != local_md5:
            raise RunnerError(
                "upload_failed",
                f"md5 mismatch for {path.name}: local {local_md5}, Drive {remote_md5}",
            )
        return result["id"]

    def _send(self, session: str, path: Path, total: int) -> dict:
        offset, retries, stalled = 0, 0, 0
        with path.open("rb") as fh:
            while True:
                fh.seek(offset)
                chunk = fh.read(CHUNK_SIZE)
                if total == 0:
                    content_range = "bytes */0"
                else:
                    content_range = f"bytes {offset}-{offset + len(chunk) - 1}/{total}"
                try:
                    resp = self.client.put(
                        session, content=chunk, headers={"Content-Range": content_range}
                    )
                except httpx.TransportError as exc:
                    resp, error = None, exc
                else:
                    error = None
                if resp is not None and resp.status_code in (200, 201):
                    return resp.json()
                if resp is not None and resp.status_code == 308:
                    new_offset = _next_offset(resp)
                    stalled = stalled + 1 if new_offset <= offset else 0
                    if stalled > MAX_STALLED_ROUNDS:
                        raise RunnerError(
                            "upload_failed",
                            f"uploading {path.name}: Google Drive made no progress "
                            f"at byte {offset} of {total}",
                        )
                    offset, retries = new_offset, 0
                    continue
                if resp is not None and resp.status_code < 500:
                    self._check(resp, f"uploading {path.name}")
                retries += 1
                if retries > MAX_CHUNK_RETRIES:
                    cause = error or f"status {resp.status_code}"
                    raise RunnerError(
                        "upload_failed", f"uploading {path.name} kept failing: {cause}"
                    )
                offset = self._resume_offset(session, total)

    def _resume_offset(self, session: str, total: int) -> int:
        """Ask Drive how much of the file it has (after a 5xx or a dropped connection).

        A failed check is retried, then the upload fails: guessing 0 would resend the file.
        """
        cause = ""
        for attempt in range(MAX_CHUNK_RETRIES + 1):
            if attempt:
                time.sleep(RESUME_BACKOFF_S * attempt)
            try:
                resp = self.client.put(session, headers={"Content-Range": f"bytes */{total}"})
            except httpx.TransportError as exc:
                cause = type(exc).__name__
                continue
            if resp.status_code >= 500:
                cause = f"status {resp.status_code}"
                continue
            if resp.status_code == 308:
                return _next_offset(resp)
            self._check(resp, "checking an upload")
            return 0
        raise RunnerError(
            "upload_failed", f"could not ask Google Drive how far an upload got: {cause}"
        )


def _next_offset(resp: httpx.Response) -> int:
    rng = resp.headers.get("Range")  # "bytes=0-1234"
    return int(rng.rsplit("-", 1)[1]) + 1 if rng else 0


class GdriveUploader:
    type = "gdrive"

    def upload(self, ctx: RunContext, output: Output, files: list[Path]) -> list[str]:
        out = output.root
        if not isinstance(out, GdriveOutput):
            raise RunnerError("unsupported_config", f"gdrive uploader got a {out.type} output")
        token = require_env(out.token_env)
        headers = {"Authorization": f"Bearer {token}"}
        redact = Redactor.from_spec(ctx.spec)
        redact.add([token])
        timeout = httpx.Timeout(120.0, connect=15.0)
        with httpx.Client(headers=headers, timeout=timeout) as client:
            drive = _Drive(client, redact)
            run_folder = drive.create_folder(ctx.spec.run_id, out.folder_id)
            for path in files:
                self._upload_tree(drive, path, run_folder)
        uri = f"https://drive.google.com/drive/folders/{run_folder}"
        return [uri] * len(files)

    def _upload_tree(self, drive: _Drive, path: Path, parent: str) -> None:
        if path.is_dir():
            folder = drive.create_folder(path.name, parent)
            for child in sorted(path.iterdir()):
                self._upload_tree(drive, child, folder)
        else:
            drive.upload_file(path, parent)
