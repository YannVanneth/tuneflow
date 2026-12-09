"""Training progress -> Reporter metric events."""

from __future__ import annotations

import time

from transformers import TrainerCallback

from tuneflow_runner.interfaces import Reporter

# Trainer log keys -> metric names in the event contract.
_RENAMES = {"learning_rate": "lr"}
_SKIP = {"total_flos", "num_input_tokens_seen"}


class MetricsCallback(TrainerCallback):
    """Emits loss, lr, epoch, tokens_per_sec and progress (0..1) at every logging step."""

    def __init__(self, reporter: Reporter, total_steps: int | None):
        self.reporter = reporter
        self.total_steps = total_steps
        self._start: float | None = None
        self._start_tokens = 0

    def on_train_begin(self, args, state, control, **kwargs):
        self._start = time.monotonic()
        self._start_tokens = getattr(state, "num_input_tokens_seen", 0) or 0

    def on_log(self, args, state, control, logs=None, **kwargs):
        values: dict[str, float] = {}
        for key, value in (logs or {}).items():
            if key in _SKIP or isinstance(value, bool) or not isinstance(value, int | float):
                continue
            values[_RENAMES.get(key, key)] = float(value)

        tokens = getattr(state, "num_input_tokens_seen", 0) or 0
        if self._start is not None and tokens > self._start_tokens:
            elapsed = time.monotonic() - self._start
            if elapsed > 0:
                values["tokens_per_sec"] = (tokens - self._start_tokens) / elapsed

        total = self.total_steps or state.max_steps
        if total:
            values["progress"] = min(1.0, state.global_step / total)
        self.reporter.metric(state.global_step, **values)
