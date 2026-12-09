"""Refuse graphs the canvas could never have made.

A graph comes from the browser, so it is untrusted. Pydantic (workflows/schemas.py) already limits node types and
the number of nodes and edges; this adds what it cannot see: config keys and value types per node type, node ids,
lines between steps, and numbers that are not finite. Values that are the right type but not allowed (out of
range, not one of the options) are not refused here: compile.py reports them as problems on the step, so people
can save a project they are still working on.
"""

import math
from typing import Any

from tuneflow_api.workflows.registry import NODE_TYPE_BY_ID
from tuneflow_api.workflows.schemas import Graph, NodeField

MAX_TEXT = 200  # longest text value (an "owner/name" repository is at most 193)
MAX_ID = 40  # dataset and model ids

BROKEN = "This project couldn't be saved because part of it is damaged. Reload the page and try again."
UNKNOWN_SETTING = "One of the steps has a setting we don't know. Reload the page and try again."
WRONG_KIND = "One of the steps has a value of the wrong kind. Reload the page and try again."
BAD_LINE = "A line on the canvas doesn't join two steps. Reload the page and try again."


class GraphInvalid(Exception):
    """The graph is refused; the message is one plain sentence (it never repeats the input)."""


def _finite(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _value_ok(field: NodeField, v: Any) -> bool:
    if v is None:  # Auto
        return True
    match field.kind:
        case "number" | "money":
            return _finite(v)
        case "toggle":
            return isinstance(v, bool)
        case "dataset" | "model":
            return isinstance(v, str) and len(v) <= MAX_ID
        case _:  # select, slider, text
            return isinstance(v, str) and len(v) <= MAX_TEXT


def validate_graph(graph: Graph) -> None:
    """Raise GraphInvalid when the graph could not have come from the canvas."""
    ids = [n.id for n in graph.nodes]
    if len(set(ids)) != len(ids) or len({e.id for e in graph.edges}) != len(graph.edges):
        raise GraphInvalid(BROKEN)
    for n in graph.nodes:
        if not (_finite(n.position.x) and _finite(n.position.y)):
            raise GraphInvalid(BROKEN)
        fields = {f.key: f for f in NODE_TYPE_BY_ID[n.type].fields}
        for key, value in n.config.items():
            if key not in fields:
                raise GraphInvalid(UNKNOWN_SETTING)
            if not _value_ok(fields[key], value):
                raise GraphInvalid(WRONG_KIND)
    known = set(ids)
    for e in graph.edges:
        if e.source not in known or e.target not in known or e.source == e.target:
            raise GraphInvalid(BAD_LINE)
