"""Periodic checkpoint syncing to the run's output destination and resume on restart.

Supported `checkpoint_target` URIs:
- `file:///abs/path` (or a plain local directory path): copy checkpoints to/from that folder.
- `hf://<owner>/<repo>[/<prefix>]`: upload/download checkpoints using the run's Hugging Face token.
- `s3://<bucket>[/<prefix>]`: upload/download checkpoints using the run's S3 credentials.
"""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path
from urllib.parse import urlparse

from transformers import TrainerCallback

from tuneflow_runner.interfaces import RunContext
from tuneflow_runner.jobspec import HfHubOutput, S3Output

_CKPT_RE = re.compile(r"^checkpoint-(\d+)$")


def _step_of(name: str) -> int | None:
    m = _CKPT_RE.match(name)
    return int(m.group(1)) if m else None


def find_latest_checkpoint(directory: Path) -> Path | None:
    """Return the `checkpoint-<N>` subfolder with the highest step N, or None."""
    if not directory.is_dir():
        return None
    best: tuple[int, Path] | None = None
    for child in directory.iterdir():
        if not child.is_dir():
            continue
        step = _step_of(child.name)
        if step is not None and (best is None or step > best[0]):
            best = (step, child)
    return best[1] if best is not None else None


def _parse_hf_target(target: str) -> tuple[str, str]:
    """`hf://owner/repo/checkpoints/run_1` -> ('owner/repo', 'checkpoints/run_1')."""
    rest = target[len("hf://") :].strip("/")
    parts = rest.split("/")
    if len(parts) < 2:
        raise ValueError(f"invalid hf checkpoint target: {target!r}")
    repo_id = f"{parts[0]}/{parts[1]}"
    prefix = "/".join(parts[2:])
    return repo_id, prefix


def _hf_token(ctx: RunContext) -> str:
    for output in ctx.spec.outputs:
        if isinstance(output.root, HfHubOutput):
            token = os.environ.get(output.root.token_env, "")
            if token:
                return token
    return os.environ.get("TF_HF_TOKEN", "")


def _s3_client(ctx: RunContext):
    import boto3

    out = next((o.root for o in ctx.spec.outputs if isinstance(o.root, S3Output)), None)
    kwargs: dict = {}
    if out is not None:
        if out.endpoint_url:
            kwargs["endpoint_url"] = out.endpoint_url
        if out.region:
            kwargs["region_name"] = out.region
        ak = os.environ.get(out.access_key_env)
        sk = os.environ.get(out.secret_key_env)
        if ak and sk:
            kwargs["aws_access_key_id"] = ak
            kwargs["aws_secret_access_key"] = sk
    return boto3.client("s3", **kwargs)


def _local_target_path(target: str) -> Path:
    if target.startswith("file://"):
        return Path(urlparse(target).path)
    return Path(target)


def sync_checkpoint(checkpoint_dir: Path, ctx: RunContext) -> None:
    """Copy or upload one `checkpoint-<step>` directory to `ctx.spec.checkpoint_target`."""
    target = ctx.spec.checkpoint_target
    if not target or not checkpoint_dir.is_dir():
        return

    if target.startswith("hf://"):
        from huggingface_hub import HfApi

        repo_id, prefix = _parse_hf_target(target)
        token = _hf_token(ctx)
        if not token:
            ctx.reporter.log("Skipping checkpoint upload: no Hugging Face token in environment", "warning")
            return
        api = HfApi(token=token)
        api.create_repo(repo_id, private=True, exist_ok=True)
        path_in_repo = f"{prefix}/{checkpoint_dir.name}".strip("/")
        api.upload_folder(
            repo_id=repo_id,
            folder_path=str(checkpoint_dir),
            path_in_repo=path_in_repo,
            commit_message=f"Checkpoint {checkpoint_dir.name} for run {ctx.spec.run_id}",
        )
        ctx.reporter.log(f"Saved {checkpoint_dir.name} to hf://{repo_id}/{path_in_repo}")
        return

    if target.startswith("s3://"):
        parsed = urlparse(target)
        bucket = parsed.netloc
        prefix = parsed.path.strip("/")
        client = _s3_client(ctx)
        for path in checkpoint_dir.rglob("*"):
            if path.is_file():
                rel = path.relative_to(checkpoint_dir).as_posix()
                key = "/".join(p for p in (prefix, checkpoint_dir.name, rel) if p)
                client.upload_file(str(path), bucket, key)
        ctx.reporter.log(f"Saved {checkpoint_dir.name} to s3://{bucket}/{prefix}")
        return

    dest = _local_target_path(target) / checkpoint_dir.name
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(checkpoint_dir, dest, dirs_exist_ok=True)
    ctx.reporter.log(f"Saved {checkpoint_dir.name} to {dest}")


def restore_latest_checkpoint(ctx: RunContext, checkpoints_dir: Path) -> str | None:
    """Restore the newest checkpoint from `checkpoint_target` into `checkpoints_dir`, if one exists.

    Returns the local checkpoint path to pass to `trainer.train(resume_from_checkpoint=...)`, or None.
    """
    target = ctx.spec.checkpoint_target
    if target:
        try:
            _download_latest(ctx, target, checkpoints_dir)
        except Exception as exc:  # noqa: BLE001 - start fresh if no checkpoint exists yet
            ctx.reporter.log(f"No prior checkpoint restored from {target}: {exc}", "warning")

    latest = find_latest_checkpoint(checkpoints_dir)
    if latest is not None:
        ctx.reporter.log(f"Resuming training from {latest.name}")
        return str(latest)
    return None


def _download_latest(ctx: RunContext, target: str, checkpoints_dir: Path) -> None:
    if target.startswith("hf://"):
        from huggingface_hub import HfApi

        repo_id, prefix = _parse_hf_target(target)
        token = _hf_token(ctx)
        if not token:
            return
        api = HfApi(token=token)
        files = api.list_repo_files(repo_id)
        base_prefix = f"{prefix}/" if prefix else ""
        best_step: int | None = None
        best_name: str | None = None
        for f in files:
            if base_prefix and not f.startswith(base_prefix):
                continue
            rel = f[len(base_prefix) :]
            head = rel.split("/", 1)[0]
            step = _step_of(head)
            if step is not None and (best_step is None or step > best_step):
                best_step, best_name = step, head
        if best_name is None:
            return
        pattern = f"{base_prefix}{best_name}/**"
        stage_dir = checkpoints_dir.parent / "_ckpt_dl"
        stage_dir.mkdir(parents=True, exist_ok=True)
        api.snapshot_download(repo_id=repo_id, allow_patterns=[pattern], local_dir=str(stage_dir))
        src = stage_dir / base_prefix / best_name if base_prefix else stage_dir / best_name
        if src.is_dir():
            dest = checkpoints_dir / best_name
            checkpoints_dir.mkdir(parents=True, exist_ok=True)
            shutil.copytree(src, dest, dirs_exist_ok=True)
        return

    if target.startswith("s3://"):
        parsed = urlparse(target)
        bucket = parsed.netloc
        prefix = parsed.path.strip("/")
        base_prefix = f"{prefix}/" if prefix else ""
        client = _s3_client(ctx)
        resp = client.list_objects_v2(Bucket=bucket, Prefix=base_prefix)
        keys = [obj["Key"] for obj in resp.get("Contents", [])]
        best_step = None
        best_name = None
        for key in keys:
            rel = key[len(base_prefix) :]
            head = rel.split("/", 1)[0]
            step = _step_of(head)
            if step is not None and (best_step is None or step > best_step):
                best_step, best_name = step, head
        if best_name is None:
            return
        ckpt_prefix = f"{base_prefix}{best_name}/"
        for key in keys:
            if not key.startswith(ckpt_prefix):
                continue
            rel_file = key[len(ckpt_prefix) :]
            if not rel_file:
                continue
            dest_file = checkpoints_dir / best_name / rel_file
            dest_file.parent.mkdir(parents=True, exist_ok=True)
            client.download_file(bucket, key, str(dest_file))
        return

    src_root = _local_target_path(target)
    latest = find_latest_checkpoint(src_root)
    if latest is not None:
        dest = checkpoints_dir / latest.name
        checkpoints_dir.mkdir(parents=True, exist_ok=True)
        shutil.copytree(latest, dest, dirs_exist_ok=True)


class CheckpointSyncCallback(TrainerCallback):
    """Syncs each newly saved `checkpoint-<step>` folder to `ctx.spec.checkpoint_target`."""

    def __init__(self, ctx: RunContext):
        self.ctx = ctx

    def on_save(self, args, state, control, **kwargs):
        out_dir = Path(args.output_dir)
        ckpt = out_dir / f"checkpoint-{state.global_step}"
        if not ckpt.is_dir():
            ckpt = find_latest_checkpoint(out_dir)
        if ckpt is None:
            return
        try:
            sync_checkpoint(ckpt, self.ctx)
        except Exception as exc:  # noqa: BLE001 - never crash training on a transient upload hiccup
            self.ctx.reporter.log(f"Checkpoint sync failed for {ckpt.name}: {exc}", "warning")
