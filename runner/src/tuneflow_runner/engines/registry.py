"""Engine lookup by the JobSpec's `engine` name."""

from __future__ import annotations

from tuneflow_runner.interfaces import Engine, RunnerError


def get_engine(name: str) -> Engine:
    """The engine called `name`; RunnerError(unsupported_config) when there is none."""
    if name == "trl":
        from tuneflow_runner.engines.trl_engine import TrlEngine

        return TrlEngine()
    if name == "unsloth":
        from tuneflow_runner.engines.unsloth_engine import UnslothEngine

        return UnslothEngine()
    if name == "axolotl":
        from tuneflow_runner.engines.axolotl_engine import AxolotlEngine

        return AxolotlEngine()
    raise RunnerError("unsupported_config", f"unknown training engine {name!r}")
