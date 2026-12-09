"""Training engines behind the Engine protocol (see interfaces.py)."""

from tuneflow_runner.engines.registry import get_engine

__all__ = ["get_engine"]
