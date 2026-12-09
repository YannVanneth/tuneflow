"""s3: upload to AWS S3 or an S3-compatible store (R2, B2) under <prefix>/<run_id>/."""

from __future__ import annotations

from pathlib import Path

import boto3

from tuneflow_runner.interfaces import RunContext, RunnerError
from tuneflow_runner.jobspec import Output, S3Output
from tuneflow_runner.uploaders import iter_files, require_env


class S3Uploader:
    type = "s3"

    def upload(self, ctx: RunContext, output: Output, files: list[Path]) -> list[str]:
        out = output.root
        if not isinstance(out, S3Output):
            raise RunnerError("unsupported_config", f"{self.type} uploader got a {out.type} output")
        client = boto3.client(
            "s3",
            endpoint_url=out.endpoint_url,
            region_name=out.region,
            aws_access_key_id=require_env(out.access_key_env),
            aws_secret_access_key=require_env(out.secret_key_env),
        )
        base = "/".join(p for p in (out.prefix.strip("/"), ctx.spec.run_id) if p)
        uris = []
        for root in files:
            for path, rel in iter_files(root):
                client.upload_file(str(path), out.bucket, f"{base}/{rel}")
            suffix = "/" if root.is_dir() else ""
            uris.append(f"s3://{out.bucket}/{base}/{root.name}{suffix}")
        return uris
