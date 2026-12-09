"""upload: send the results to every output the JobSpec lists.

Every output is attempted even when an earlier one fails. Successful uploads still report their
artifacts; at the end the stage raises upload_failed naming each output that failed.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from tuneflow_runner.interfaces import ArtifactKind, RunContext, RunnerError
from tuneflow_runner.jobspec import GdriveOutput, HfHubOutput, LocalOutput, Output, S3Output
from tuneflow_runner.uploaders import get_uploader, path_size

MAX_ERROR_CHARS = 500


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


def _secret_values(output: Output) -> list[str]:
    names = [
        getattr(output.root, attr, None)
        for attr in ("token_env", "access_key_env", "secret_key_env")
    ]
    return [v for n in names if n and (v := os.environ.get(n))]


def _describe(exc: Exception, secrets: list[str]) -> str:
    text = exc.detail if isinstance(exc, RunnerError) else f"{type(exc).__name__}: {exc}"
    for secret in secrets:
        text = text.replace(secret, "***")
    text = " ".join(text.split())
    return text[:MAX_ERROR_CHARS]


def upload(ctx: RunContext) -> None:
    outputs = ctx.spec.outputs
    if not outputs:
        return
    groups = _groups(ctx)
    if not groups:
        raise RunnerError("unknown", "upload: the run produced nothing to upload")

    failures: list[str] = []
    for output in outputs:
        label = output_label(output)
        ctx.reporter.log(f"Uploading to {label}")
        try:
            uploader = get_uploader(output.root.type)
            uris = uploader.upload(ctx, output, [g.path for g in groups])
        except Exception as exc:  # noqa: BLE001 - every output is attempted, whatever failed
            reason = _describe(exc, _secret_values(output))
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
