"""GGUF artifact resolution and LRU disk cache under <data_dir>/playground."""

from __future__ import annotations

import json
import os
import re
import socket
from pathlib import Path
from urllib.parse import urljoin, urlparse, urlsplit, urlunsplit

import httpx

from tuneflow_api.ingest import url_fetch
from tuneflow_api.models import Artifact, Run
from tuneflow_api.playground.schemas import CACHE_MAX_BYTES

_DRIVE_FILE_RE = re.compile(r"^https://drive\.google\.com/file/d/([^/?#]+)", re.IGNORECASE)
_HF_REPO_RE = re.compile(r"^https://huggingface\.co/([^/]+/[^/?#]+)/?$", re.IGNORECASE)
DOWNLOAD_TIMEOUT_S = 300.0
MAX_REDIRECTS = 10
ALLOWED_EXACT_HOSTS = frozenset({
    "huggingface.co",
    "hf.co",
    "drive.google.com",
    "drive.usercontent.google.com",
})
ALLOWED_HOST_SUFFIXES = (".huggingface.co", ".hf.co", ".googleusercontent.com")


class UnsafeModelUrlError(ValueError):
    """Plain-language error raised when a model file URL fails SSRF or host checks."""


def _is_allowed_host(host: str) -> bool:
    h = host.lower().rstrip(".")
    return h in ALLOWED_EXACT_HOSTS or any(h.endswith(s) for s in ALLOWED_HOST_SUFFIXES)


def resolve_host(host: str, port: int) -> list[str]:
    """Resolve `host` to IP strings (monkeypatched in tests)."""
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(info[4][0] for info in infos))


def _checked_https_target(url: str) -> tuple[str, str, str]:
    """Validate scheme, host allowlist, and resolved IPs for one hop. Returns (connect_url, host_header, sni)."""
    cleaned = url.strip()
    try:
        parts = urlsplit(cleaned)
        port = parts.port or 443
    except ValueError:
        raise UnsafeModelUrlError("That model file address is not valid.") from None
    if parts.scheme.lower() != "https":
        raise UnsafeModelUrlError("Only https:// model file addresses are allowed.")
    try:
        name = (parts.hostname or "").encode("idna").decode("ascii").lower().rstrip(".") if parts.hostname else ""
    except UnicodeError:
        raise UnsafeModelUrlError("That model file address is not valid.") from None
    if not name or not _is_allowed_host(name):
        raise UnsafeModelUrlError("That model file address is not from an allowed host.")
    try:
        addresses = resolve_host(name, port)
    except (OSError, UnicodeError):
        raise UnsafeModelUrlError("Could not find the model file host. Please try again.") from None
    if not addresses:
        raise UnsafeModelUrlError("Could not find the model file host. Please try again.")
    if any(url_fetch.is_blocked_ip(a) for a in addresses):
        raise UnsafeModelUrlError("That model file address points to a private or local network and cannot be used.")
    ip = addresses[0]
    ip_host = f"[{ip}]" if ":" in ip else ip
    netloc = ip_host if port == 443 else f"{ip_host}:{port}"
    shown = f"[{name}]" if ":" in name else name
    host_header = shown if port == 443 else f"{shown}:{port}"
    target = urlunsplit(("https", netloc, parts.path or "/", parts.query, ""))
    return target, host_header, name


def find_gguf_url(run: Run, artifacts: list[Artifact]) -> str | None:
    """Return a downloadable HTTPS URL on an allowed host for the run's GGUF artifact, or None."""
    for art in artifacts:
        if art.kind != "gguf":
            continue
        uri = (art.uri or "").strip()
        if not uri.lower().startswith("https://"):
            continue
        parsed = urlparse(uri)
        host = (parsed.hostname or "").lower().rstrip(".")
        if not _is_allowed_host(host):
            continue

        meta: dict = {}
        try:
            meta = json.loads(art.meta_json or "{}")
        except ValueError:
            meta = {}

        if parsed.path.lower().endswith(".gguf"):
            return uri

        # Google Drive view link -> direct download URL
        m_drive = _DRIVE_FILE_RE.match(uri)
        if m_drive:
            return f"https://drive.google.com/uc?export=download&id={m_drive.group(1)}"

        # Hugging Face repo root URL + recorded filename
        m_hf = _HF_REPO_RE.match(uri)
        filename = meta.get("filename") if isinstance(meta, dict) else None
        if isinstance(filename, str):
            clean_name = filename.strip().lstrip("/")
            if clean_name and ".." not in clean_name.split("/"):
                if m_hf:
                    return f"https://huggingface.co/{m_hf.group(1)}/resolve/main/{clean_name}"
                if run.hf_repo:
                    return f"https://huggingface.co/{run.hf_repo}/resolve/main/{clean_name}"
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

    tmp = cache_dir / f".{safe_id}.gguf.part"
    try:
        current = url.strip()
        with httpx.Client(timeout=DOWNLOAD_TIMEOUT_S, follow_redirects=False, trust_env=False) as http:
            for _hop in range(MAX_REDIRECTS + 1):
                connect_url, host_header, sni = _checked_https_target(current)
                headers: dict[str, str] = {"Host": host_header}
                if hf_token and (sni == "huggingface.co" or sni.endswith(".huggingface.co")):
                    headers["Authorization"] = f"Bearer {hf_token}"
                req = http.build_request("GET", connect_url, headers=headers, extensions={"sni_hostname": sni})
                resp = http.send(req, stream=True)
                try:
                    if resp.is_redirect:
                        location = resp.headers.get("location", "")
                        if not location:
                            raise UnsafeModelUrlError("The model file host returned an incomplete redirect.")
                        current = urljoin(current, location)
                        continue
                    resp.raise_for_status()
                    with tmp.open("wb") as fh:
                        for chunk in resp.iter_bytes(chunk_size=1024 * 1024):
                            if chunk:
                                fh.write(chunk)
                    break
                finally:
                    resp.close()
            else:
                raise UnsafeModelUrlError("The model file address redirected too many times.")
        tmp.replace(target)
        os.utime(target, None)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise

    _evict_lru(cache_dir, max_bytes, keep=target)
    return target
