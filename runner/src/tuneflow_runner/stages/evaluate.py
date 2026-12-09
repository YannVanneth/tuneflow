"""evaluate: score the trained model on the held-out split and report eval_loss."""

from __future__ import annotations

from tuneflow_runner.interfaces import RunContext, RunnerError


def evaluate(ctx: RunContext) -> None:
    if not ctx.spec.post.eval:
        return
    if ctx.dataset is None or not ctx.dataset.n_eval or ctx.dataset.eval_path is None:
        ctx.reporter.log("Skipping evaluation: no examples were held out", level="warning")
        return
    if ctx.engine is None:
        raise RunnerError("unknown", "evaluate ran before a model was trained (no engine)")

    results = {k: float(v) for k, v in ctx.engine.evaluate(ctx).items()}
    if "eval_loss" not in results:
        raise RunnerError(
            "unknown", f"engine {ctx.engine.name!r} returned no eval_loss ({sorted(results)})"
        )
    ctx.metrics.update(results)
    ctx.reporter.metric(int(ctx.metrics.get("global_step", 0)), **results)
