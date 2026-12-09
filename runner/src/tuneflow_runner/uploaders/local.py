"""local: copy results to a folder on the GPU box (local runs and the smoke test)."""

from __future__ import annotations

import shutil
from pathlib import Path

from tuneflow_runner.interfaces import RunContext, RunnerError
from tuneflow_runner.jobspec import LocalOutput, Output


class LocalUploader:
    type = "local"

    def upload(self, ctx: RunContext, output: Output, files: list[Path]) -> list[str]:
        out = output.root
        if not isinstance(out, LocalOutput):
            raise RunnerError("unsupported_config", f"{self.type} uploader got a {out.type} output")
        dest = Path(out.path) / ctx.spec.run_id
        dest.mkdir(parents=True, exist_ok=True)
        uris = []
        for src in files:
            target = dest / src.name
            if src.is_dir():
                shutil.copytree(src, target, dirs_exist_ok=True)
            else:
                shutil.copy2(src, target)
            uris.append(str(target))
        return uris
