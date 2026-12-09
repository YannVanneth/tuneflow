"""The load_and_train stage: pick the engine, check it can run the spec, then train."""

from __future__ import annotations

from tuneflow_runner.engines import get_engine
from tuneflow_runner.interfaces import RunContext, RunnerError


def load_and_train(ctx: RunContext) -> None:
    """Train the model; sets ctx.engine, ctx.adapter_dir and ctx.model_handle."""
    if ctx.dataset is None:
        raise RunnerError("bad_data", "no prepared training data: prepare_data must run first")
    engine = get_engine(ctx.spec.engine)
    reason = engine.supports(ctx.spec)
    if reason:
        raise RunnerError("unsupported_config", reason)

    ctx.engine = engine
    ctx.reporter.log(
        f"Training {ctx.spec.model.base} with the {engine.name} engine "
        f"({ctx.spec.method.type}, {ctx.spec.method.objective}) on {ctx.dataset.n_train} examples"
    )
    engine.train(ctx)
    if ctx.adapter_dir is None or ctx.model_handle is None:
        raise RunnerError("unknown", f"the {engine.name} engine finished without a trained model")
