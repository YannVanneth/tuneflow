"""hf_hub: push the model, GGUF files and Modelfile to a Hugging Face repo."""

from __future__ import annotations

from pathlib import Path

from huggingface_hub import HfApi

from tuneflow_runner.interfaces import RunContext, RunnerError
from tuneflow_runner.jobspec import HfHubOutput, Output
from tuneflow_runner.uploaders import require_env


class HfHubUploader:
    type = "hf_hub"

    def upload(self, ctx: RunContext, output: Output, files: list[Path]) -> list[str]:
        out = output.root
        if not isinstance(out, HfHubOutput):
            raise RunnerError("unsupported_config", f"{self.type} uploader got a {out.type} output")
        api = HfApi(token=require_env(out.token_env))
        api.create_repo(out.repo_id, private=out.private, exist_ok=True)
        message = f"Upload from run {ctx.spec.run_id}"
        for path in files:
            if path.is_dir():
                # The model folder goes to the repo root so the repo loads with from_pretrained.
                api.upload_folder(
                    repo_id=out.repo_id, folder_path=str(path), commit_message=message
                )
            else:
                api.upload_file(
                    repo_id=out.repo_id,
                    path_or_fileobj=str(path),
                    path_in_repo=path.name,
                    commit_message=message,
                )
        return [f"https://huggingface.co/{out.repo_id}"] * len(files)
