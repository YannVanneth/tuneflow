"""Upload targets. Each implements interfaces.Uploader.

Convention shared by every uploader: `upload(ctx, output, paths)` takes files and folders and
returns one URI per input path, in the same order, so the upload stage can report an artifact
per file group. A folder keeps its own name at the destination (``<run_id>/<folder>/...``).
Failures raise RunnerError("upload_failed", ...); details never contain secret values.
"""

from __future__ import annotations

import importlib
import os
from collections.abc import Iterator
from pathlib import Path

from tuneflow_runner.interfaces import RunnerError, Uploader

_MODULES = {
    "hf_hub": ("tuneflow_runner.uploaders.hf_hub", "HfHubUploader"),
    "gdrive": ("tuneflow_runner.uploaders.gdrive", "GdriveUploader"),
    "s3": ("tuneflow_runner.uploaders.s3", "S3Uploader"),
    "local": ("tuneflow_runner.uploaders.local", "LocalUploader"),
}


def get_uploader(output_type: str) -> Uploader:
    """The uploader for an output type. Imported lazily: each pulls its own client library."""
    if output_type not in _MODULES:
        raise RunnerError("unsupported_config", f"unknown output type {output_type!r}")
    module, cls = _MODULES[output_type]
    return getattr(importlib.import_module(module), cls)()


def require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RunnerError("upload_failed", f"environment variable {name} is not set")
    return value


def iter_files(root: Path) -> Iterator[tuple[Path, str]]:
    """Every file under root (or root itself) with its POSIX path relative to root's parent."""
    if root.is_file():
        yield root, root.name
        return
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        yield path, path.relative_to(root.parent).as_posix()


def path_size(path: Path) -> int:
    return sum(p.stat().st_size for p, _ in iter_files(path))
