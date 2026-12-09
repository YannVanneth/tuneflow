"""Run the stages of one job in order over a shared RunContext.

STAGES holds the real stage functions, one per stage name in `interfaces.STAGES` and in that
order; tests swap one in with `register_stage(name, fn)` (or use the no-op `_placeholder`).
A stage whose JobSpec switch is off is skipped. The first failing stage ends the run with one `failure` event and the
`failed` status, and `run_pipeline` returns the process exit code.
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
        rep.status(name)
        try:
            fn(ctx)
        except (Exception, KeyboardInterrupt) as exc:  # noqa: BLE001 - every failure is reported
            return _fail(ctx, name, exc)
    rep.status("succeeded")
    return 0


def _fail(ctx: RunContext, stage: str, exc: BaseException) -> int:
    code = classify(exc)
    if code == "unknown" and stage == "upload":
        code = "upload_failed"
    if isinstance(exc, RunnerError):
        detail = f"{stage}: {exc.detail}"
    else:
        detail = f"{stage}: {type(exc).__name__}: {exc}"
    if code == "unknown" and is_host_memory_error(exc):
        detail = f"{stage}: host memory ran out ({type(exc).__name__}: {exc})"
    # The reporter redacts secrets from both the traceback and the detail.
    ctx.reporter.log("".join(traceback.format_exception(exc)).rstrip(), level="error")
    ctx.reporter.failure(code, detail)
    ctx.reporter.status("failed")
    return exit_code(code)
