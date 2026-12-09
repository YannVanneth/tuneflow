"""GGUF artifact resolution and LRU disk cache under <data_dir>/playground."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from urllib.parse import urlparse

import httpx

from tuneflow_api.models import Artifact, Run
from tuneflow_api.playground.schemas import CACHE_MAX_BYTES

_DRIVE_FILE_RE = re.compile(r"drive\.google\.com/file/d/([^/?#]+)", re.IGNORECASE)
_HF_REPO_RE = re.compile(r"^https?://huggingface\.co/([^/]+/[^/?#]+)/?$", re.IGNORECASE)
DOWNLOAD_TIMEOUT_S = 300.0


def find_gguf_url(run: Run, artifacts: list[Artifact]) -> str | None:
    """Return a downloadable HTTP(S) URL for the run's GGUF artifact, or None if not saved."""
    for art in artifacts:
        if art.kind != "gguf":
            continue
        uri = (art.uri or "").strip()
        if not uri.lower().startswith(("http://", "https://")):
            continue
        meta: dict = {}
        try:
            meta = json.loads(art.meta_json or "{}")
        except ValueError:
            meta = {}

        parsed = urlparse(uri)
        if parsed.path.lower().endswith(".gguf"):
            return uri

        # Google Drive view link -> direct download URL
        m_drive = _DRIVE_FILE_RE.search(uri)
        if m_drive:
            return f"https://drive.google.com/uc?export=download&id={m_drive.group(1)}"

        # Hugging Face repo root URL + recorded filename
        m_hf = _HF_REPO_RE.match(uri)
        filename = meta.get("filename") if isinstance(meta, dict) else None
        if m_hf and isinstance(filename, str) and filename.strip():
            return f"https://huggingface.co/{m_hf.group(1)}/resolve/main/{filename.strip()}"

        if run.hf_repo and isinstance(filename, str) and filename.strip():
            return f"https://huggingface.co/{run.hf_repo}/resolve/main/{filename.strip()}"

        return uri
    return None


def _evict_lru(cache_dir: Path, max_bytes: int, *, keep: Path) -> None:
    """Evict least-recently-used .gguf files until total size <= max_bytes."""
    files = [p for p in cache_dir.glob("*.gguf") if p.is_file()]
    total = sum(p.stat().st_size for p in files)
    if total <= max_bytes:
        return
    # Oldest mtime first; never evict the file we just fetched.
    candidates = sorted(
        (p for p in files if p.resolve() != keep.resolve()),
        key=lambda p: p.stat().st_mtime,
    )
    for victim in candidates:
        if total <= max_bytes:
            break
        try:
            size = victim.stat().st_size
            victim.unlink(missing_ok=True)
            total -= size
        except OSError:
            continue


def ensure_cached_gguf(
    cache_dir: Path,
    run_id: str,
    url: str,
    *,
    hf_token: str | None = None,
    max_bytes: int = CACHE_MAX_BYTES,
) -> Path:
    """Download the run's GGUF once into `cache_dir` and evict LRU entries over `max_bytes`."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    safe_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", run_id)
    target = cache_dir / f"{safe_id}.gguf"

    if target.is_file() and target.stat().st_size > 0:
        os.utime(target, None)
        return target

    headers: dict[str, str] = {}
    host = (urlparse(url).hostname or "").lower()
    if hf_token and (host == "huggingface.co" or host.endswith(".huggingface.co")):
        headers["Authorization"] = f"Bearer {hf_token}"

    tmp = cache_dir / f".{safe_id}.gguf.part"
    try:
        with (
            httpx.Client(timeout=DOWNLOAD_TIMEOUT_S, follow_redirects=True) as http,
            http.stream("GET", url, headers=headers) as resp,
        ):
            resp.raise_for_status()
            with tmp.open("wb") as fh:
                for chunk in resp.iter_bytes(chunk_size=1024 * 1024):
                    if chunk:
                        fh.write(chunk)
        tmp.replace(target)
        os.utime(target, None)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise

    _evict_lru(cache_dir, max_bytes, keep=target)
    return target
