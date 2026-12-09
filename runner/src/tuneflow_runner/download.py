"""Fetch a file the JobSpec points at (dataset, compare questions) onto the GPU box."""

from __future__ import annotations

import os
import shutil
import time
from pathlib import Path
from urllib.parse import unquote, urlsplit
from urllib.request import url2pathname

import httpx

from tuneflow_runner.interfaces import RunnerError

RETRIES = 3
BACKOFF_SECONDS = 2.0
CHUNK_BYTES = 1 << 20
_TIMEOUT = httpx.Timeout(30.0, read=120.0)
# Overall limit, retries included: a server that trickles bytes never trips the read timeout.
DEADLINE_SECONDS = 2 * 3600.0


def safe_url(url: str) -> str:
    """The URL without query string or credentials: signed URLs carry their secret there."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.port:
        host = f"{host}:{parts.port}"
    return f"{parts.scheme}://{host}{parts.path}"


class _Retryable(Exception):
    pass


def download(
    url: str, dest: Path, *, retries: int = RETRIES, deadline_s: float = DEADLINE_SECONDS
) -> Path:
    """Save `url` (https, http or file) to `dest` and return `dest`.

    HTTP downloads are streamed to a temporary file next to `dest`, then renamed, so a failed
    download never leaves a partial file behind. Network errors, 429 and 5xx are retried
    `retries` times with exponential backoff; other HTTP errors fail at once. The whole
    download, retries included, must finish within `deadline_s`. Every failure
    raises RunnerError("download_failed") with a detail that omits the URL's query string.
    """
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    scheme = urlsplit(url).scheme.lower()
    shown = safe_url(url)

    if scheme == "file":
        return _copy_local(url, dest, shown)
    if scheme not in ("http", "https"):
        raise RunnerError("download_failed", f"unsupported URL scheme {scheme!r} for {shown}")

    tmp = dest.with_name(dest.name + ".part")
    deadline = time.monotonic() + deadline_s
    last = ""
    for attempt in range(retries + 1):
        if attempt:
            time.sleep(BACKOFF_SECONDS * 2 ** (attempt - 1))
        try:
            _stream(url, tmp, deadline, deadline_s)
            os.replace(tmp, dest)
            return dest
        except _Retryable as exc:
            last = str(exc)
        except httpx.HTTPError as exc:
            last = type(exc).__name__
        finally:
            tmp.unlink(missing_ok=True)
    raise RunnerError(
        "download_failed", f"{shown}: gave up after {retries + 1} attempts ({last})"
    )


def _stream(url: str, tmp: Path, deadline: float, deadline_s: float) -> None:
    with httpx.stream("GET", url, follow_redirects=True, timeout=_TIMEOUT) as resp:
        if resp.status_code == 429 or resp.status_code >= 500:
            raise _Retryable(f"HTTP {resp.status_code}")
        if resp.status_code >= 400:
            raise RunnerError(
                "download_failed", f"{safe_url(url)}: HTTP {resp.status_code}"
            )
        with tmp.open("wb") as fh:
            for chunk in resp.iter_bytes(CHUNK_BYTES):
                if time.monotonic() > deadline:
                    raise RunnerError(
                        "download_failed",
                        f"{safe_url(url)}: took longer than {deadline_s:g} s",
                    )
                fh.write(chunk)


def _copy_local(url: str, dest: Path, shown: str) -> Path:
    src = Path(url2pathname(unquote(urlsplit(url).path)))
    try:
        if src.resolve() != dest.resolve():
            shutil.copyfile(src, dest)
    except OSError as exc:
        raise RunnerError("download_failed", f"{shown}: {exc.strerror or type(exc).__name__}")
    return dest
