"""upload: send the results to every output the JobSpec lists.

Every output is attempted even when an earlier one fails. Successful uploads still report their
artifacts; at the end the stage raises upload_failed naming each output that failed.

Output tokens (Drive, Hugging Face) are short-lived OAuth tokens that can expire during a long
run. When the JobSpec's callback has a `tokens_url`, the stage first fetches fresh ones from the
API: GET with the callback token, answered with {"env": {NAME: value}}. Only variables the
outputs name are set, their values are masked from then on, and a failed refresh is a warning:
the existing tokens may still work.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from tuneflow_runner.download import safe_url
from tuneflow_runner.interfaces import ArtifactKind, RunContext, RunnerError
from tuneflow_runner.jobspec import GdriveOutput, HfHubOutput, LocalOutput, Output, S3Output
from tuneflow_runner.redact import Redactor
from tuneflow_runner.uploaders import get_uploader, path_size

MAX_ERROR_CHARS = 500
TOKEN_REFRESH_ATTEMPTS = 3
TOKEN_REFRESH_BACKOFF_S = 2.0
TOKEN_REFRESH_TIMEOUT_S = 30.0
OUTPUT_SECRET_ATTRS = ("token_env", "access_key_env", "secret_key_env")


@dataclass
class _Group:
    kind: ArtifactKind
    path: Path
    meta: dict = field(default_factory=dict)


def _groups(ctx: RunContext) -> list[_Group]:
    groups: list[_Group] = []
    if ctx.merged_dir is not None:
        groups.append(_Group("merged", ctx.merged_dir))
    # The small adapter is kept even when a merged copy exists: it is what people reload to
    # keep training or to swap onto the base model. (A full fine-tune has no adapter.)
    if ctx.adapter_dir is not None and ctx.adapter_dir != ctx.merged_dir:
        kind: ArtifactKind = "merged" if ctx.spec.method.type == "full" else "adapter"
        groups.append(_Group(kind, ctx.adapter_dir))
    for gguf in ctx.gguf_files:
        quant = gguf.stem.removeprefix("model-")
        groups.append(_Group("gguf", gguf, {"quant": quant}))
    if ctx.modelfile is not None:
        groups.append(_Group("modelfile", ctx.modelfile))
    if ctx.compare_file is not None:
        groups.append(_Group("compare", ctx.compare_file))
    return groups


def output_label(output: Output) -> str:
    out = output.root
    if isinstance(out, HfHubOutput):
        return f"hf_hub({out.repo_id})"
    if isinstance(out, GdriveOutput):
        return f"gdrive({out.folder_id})"
    if isinstance(out, S3Output):
        return f"s3({'/'.join(p for p in (out.bucket, out.prefix.strip('/')) if p)})"
    if isinstance(out, LocalOutput):
        return f"local({out.path})"
    return out.type


def _describe(exc: Exception, redact: Redactor) -> str:
    text = exc.detail if isinstance(exc, RunnerError) else f"{type(exc).__name__}: {exc}"
    # Redact first: cutting first could split a secret so it no longer matches.
    text = " ".join(redact(text).split())
    return text[:MAX_ERROR_CHARS]


def _output_secret_names(ctx: RunContext) -> set[str]:
    names = set()
    for output in ctx.spec.outputs:
        for attr in OUTPUT_SECRET_ATTRS:
            if name := getattr(output.root, attr, None):
                names.add(name)
    return names


def _fetch_tokens(url: str, bearer: str) -> dict[str, str]:
    last = ""
    for attempt in range(TOKEN_REFRESH_ATTEMPTS):
        if attempt:
            time.sleep(TOKEN_REFRESH_BACKOFF_S * attempt)
        try:
            resp = httpx.get(
                url, headers={"Authorization": f"Bearer {bearer}"}, timeout=TOKEN_REFRESH_TIMEOUT_S
            )
        except httpx.HTTPError as exc:
            last = type(exc).__name__
            continue
        if resp.status_code >= 500 or resp.status_code == 429:
            last = f"HTTP {resp.status_code}"
            continue
        if resp.status_code >= 400:
            raise ValueError(f"HTTP {resp.status_code}")
        try:
            env = resp.json().get("env")
        except (ValueError, AttributeError):
            env = None
        if not isinstance(env, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in env.items()
        ):
            raise ValueError("the answer is not {\"env\": {NAME: value}}")
        return env
    raise ValueError(f"gave up after {TOKEN_REFRESH_ATTEMPTS} attempts ({last})")


def refresh_tokens(ctx: RunContext) -> None:
    """Fetch fresh output tokens from the callback's tokens_url, if the JobSpec has one."""
    url = ctx.spec.callback.tokens_url
    if not url:
        return
    shown = safe_url(url)  # a signed URL carries its secret in the query string
    bearer = os.environ.get(ctx.spec.callback.token_env, "")
    if not bearer:
        ctx.reporter.log(
            f"Could not refresh upload tokens from {shown}: "
            f"{ctx.spec.callback.token_env} is not set; using the current ones",
            "warning",
        )
        return
    try:
        env = _fetch_tokens(url, bearer)
    except ValueError as exc:
        ctx.reporter.log(
            f"Could not refresh upload tokens from {shown}: {exc}; using the current ones",
            "warning",
        )
        return
    allowed = _output_secret_names(ctx)
    fresh = {k: v for k, v in env.items() if k in allowed}
    # Mask the new values before anything else can print them.
    redactor = getattr(ctx.reporter, "redactor", None)
    if isinstance(redactor, Redactor):
        redactor.add(fresh.values())
    os.environ.update(fresh)
    ignored = sorted(set(env) - allowed)
    if ignored:
        ctx.reporter.log(
            f"Ignored refreshed variables no output uses: {', '.join(ignored)}", "warning"
        )
    ctx.reporter.log(f"Refreshed upload tokens: {', '.join(sorted(fresh)) or 'none'}")


def upload(ctx: RunContext) -> None:
    outputs = ctx.spec.outputs
    if not outputs:
        return
    refresh_tokens(ctx)
    groups = _groups(ctx)
    if not groups:
        raise RunnerError("unknown", "upload: the run produced nothing to upload")

    redact = Redactor.from_spec(ctx.spec)
    failures: list[str] = []
    for output in outputs:
        label = output_label(output)
        ctx.reporter.log(f"Uploading to {label}")
        try:
            uploader = get_uploader(output.root.type)
            uris = uploader.upload(ctx, output, [g.path for g in groups])
        except Exception as exc:  # noqa: BLE001 - every output is attempted, whatever failed
            reason = _describe(exc, redact)
            ctx.reporter.log(f"Upload to {label} failed: {reason}", "error")
            failures.append(f"{label}: {reason}")
            continue
        for group, uri in zip(groups, uris, strict=True):
            ctx.reporter.artifact(
                group.kind,
                uri,
                size_bytes=path_size(group.path),
                meta={"output": label, **group.meta},
            )

    if failures:
        raise RunnerError("upload_failed", "failed outputs: " + "; ".join(failures))
