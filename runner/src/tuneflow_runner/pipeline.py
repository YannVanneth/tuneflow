"""Run the stages of one job in order over a shared RunContext.

STAGES holds the real stage functions, one per stage name in `interfaces.STAGES` and in that
order; tests swap one in with `register_stage(name, fn)` (or use the no-op `_placeholder`).
A stage whose JobSpec switch is off is skipped.

The extras after training (evaluate, compare, merge, export_gguf) are best effort: when one
fails, a warning is logged, the stage is added to `ctx.skipped`, and the run goes on so the
trained model is still uploaded. Without a merged model, GGUF export is skipped too and the
adapter is uploaded alone. The final `succeeded` status names the skipped stages in its
message ("skipped: merge, export_gguf").

Any other failing stage, or a cancel at any point, ends the run with one `failure` event and
the `failed` status. `run_pipeline` returns the process exit code.
"""

from __future__ import annotations

import traceback
from collections.abc import Callable

from tuneflow_runner.failures import classify, exit_code, is_host_memory_error
from tuneflow_runner.interfaces import STAGES as STAGE_NAMES
from tuneflow_runner.interfaces import RunContext, RunnerError
from tuneflow_runner.jobspec import JobSpec
from tuneflow_runner.stages.compare import compare
from tuneflow_runner.stages.evaluate import evaluate
from tuneflow_runner.stages.export_gguf import export_gguf
from tuneflow_runner.stages.merge import merge
from tuneflow_runner.stages.prepare_data import prepare_data
from tuneflow_runner.stages.train import load_and_train
from tuneflow_runner.stages.upload import upload

StageFn = Callable[[RunContext], None]

# Failing here loses an extra, not the trained model: log, skip and keep going to upload.
BEST_EFFORT = frozenset({"evaluate", "compare", "merge", "export_gguf"})


def _placeholder(ctx: RunContext) -> None:
    """A no-op stage, for tests that run the pipeline without the real work."""


_REAL_STAGES: dict[str, StageFn] = {
    "prepare_data": prepare_data,
    "load_and_train": load_and_train,
    "evaluate": evaluate,
    "compare": compare,
    "merge": merge,
    "export_gguf": export_gguf,
    "upload": upload,
}

STAGES: list[tuple[str, StageFn]] = [(name, _REAL_STAGES[name]) for name in STAGE_NAMES]


def register_stage(name: str, fn: StageFn) -> None:
    """Replace the placeholder for `name`, keeping the stage order fixed."""
    for i, (existing, _) in enumerate(STAGES):
        if existing == name:
            STAGES[i] = (name, fn)
            return
    raise ValueError(f"unknown stage {name!r}; expected one of {', '.join(STAGE_NAMES)}")


def stage_enabled(name: str, spec: JobSpec) -> bool:
    """Optional stages run only when their JobSpec switch is on."""
    post = spec.post
    match name:
        case "evaluate":
            return post.eval
        case "compare":
            return bool(post.compare_questions_url)
        case "merge":
            return post.merge
        case "export_gguf":
            return bool(post.gguf)
        case "upload":
            return bool(spec.outputs)
    return True


def run_pipeline(ctx: RunContext) -> int:
    """Run every enabled stage. Returns 0, or 2 (bad data/settings), 3 (out of memory), 1."""
    rep = ctx.reporter
    rep.status("starting")
    for name, fn in list(STAGES):
        if not stage_enabled(name, ctx.spec):
            rep.log(f"skipping {name}: turned off in the job spec")
            continue
        if name == "export_gguf" and "merge" in ctx.skipped:
            rep.log("Skipping GGUF export: it needs the merged model, and merging failed", "warning")
            ctx.skipped.append(name)
            continue
        rep.status(name)
        try:
            fn(ctx)
        except Exception as exc:  # noqa: BLE001 - every failure is reported
            if name not in BEST_EFFORT:
                return _fail(ctx, name, exc)
            _skip(ctx, name, exc)
        except KeyboardInterrupt as exc:  # a cancel always ends the run
            return _fail(ctx, name, exc)
    message = f"skipped: {', '.join(ctx.skipped)}" if ctx.skipped else ""
    rep.status("succeeded", message)
    return 0


def _detail(stage: str, exc: BaseException) -> str:
    if isinstance(exc, RunnerError):
        return f"{stage}: {exc.detail}"
    return f"{stage}: {type(exc).__name__}: {exc}"


def _skip(ctx: RunContext, stage: str, exc: Exception) -> None:
    """A best-effort stage failed: drop what it half made, warn, and carry on."""
    match stage:
        case "merge":
            ctx.merged_dir = None
        case "export_gguf":
            ctx.gguf_files, ctx.modelfile = [], None
        case "compare":
            ctx.compare_file = None
    ctx.skipped.append(stage)
    # The reporter redacts secrets from both lines.
    ctx.reporter.log("".join(traceback.format_exception(exc)).rstrip(), level="warning")
    ctx.reporter.log(
        f"{stage} could not finish; continuing without it ({_detail(stage, exc)})",
        level="warning",
    )


def _fail(ctx: RunContext, stage: str, exc: BaseException) -> int:
    code = classify(exc)
    if code == "unknown" and stage == "upload":
        code = "upload_failed"
    detail = _detail(stage, exc)
    if code == "unknown" and is_host_memory_error(exc):
        detail = f"{stage}: host memory ran out ({type(exc).__name__}: {exc})"
    # The reporter redacts secrets from both the traceback and the detail.
    ctx.reporter.log("".join(traceback.format_exception(exc)).rstrip(), level="error")
    ctx.reporter.failure(code, detail)
    ctx.reporter.status("failed")
    return exit_code(code)
