"""merge: fold the trained adapter into the base model (fp16) so it can be exported and shared."""

from __future__ import annotations

from tuneflow_runner.interfaces import RunContext, RunnerError
from tuneflow_runner.uploaders import path_size


def merge(ctx: RunContext) -> None:
    spec = ctx.spec
    if not spec.post.merge:
        ctx.reporter.log("Merging was not requested; keeping the adapter only.")
        return
    if spec.method.type == "full":
        # A full fine-tune already saved a complete model: there is nothing to merge.
        if ctx.adapter_dir is None:
            raise RunnerError("unknown", "merge: full fine-tune finished without a saved model")
        ctx.merged_dir = ctx.adapter_dir
    else:
        if ctx.engine is None:
            raise RunnerError("unknown", "merge: no training engine on the run context")
        out_dir = ctx.workdir / "merged-model"
        ctx.reporter.log("Merging the adapter into the base model")
        ctx.merged_dir = ctx.engine.merge(ctx, out_dir)
    ctx.reporter.artifact("merged", str(ctx.merged_dir), size_bytes=path_size(ctx.merged_dir))
