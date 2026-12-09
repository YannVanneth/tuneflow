"""Turn a canvas graph into the same training choices the simple form sends (runs.schemas.RunChoices).

Only the graph is looked at here: steps, lines and values. What depends on the person and the app (their
training file, the team limits, the Hugging Face token, the price) is checked in check.py.
Run validate.validate_graph first: this module assumes every config key and value kind is known.
"""

from collections import defaultdict
from typing import Any

from pydantic import ValidationError

from tuneflow_api.estimator.catalog import get_model
from tuneflow_api.hf_repos import BAD_NAME, REPO_ID
from tuneflow_api.runs.schemas import RunChoices
from tuneflow_api.workflows.registry import NODE_TYPE_BY_ID, NODE_TYPES
from tuneflow_api.workflows.schemas import Fix, Graph, GraphNode, NodeField, Problem

ADVANCED = ("method", "epochs", "learning_rate", "lora_rank", "max_seq_len")
PICK_DATASET = "Pick a training file."
TYPE_REPO = "Type where to save it, as owner/name, for example my-team/support-bot."
UNKNOWN_MODEL = "That brain isn't available. Pick one of the offered brains."
BAD_ADVANCED = "One of the advanced settings isn't allowed. Change it, or set it back to Auto."


def _num(v: float) -> str:
    return f"{v:g}"


def missing_message(label: str) -> str:
    return f"Add the “{label}” step."


def duplicate_message(label: str) -> str:
    return f"There can be only one “{label}” step. Remove the extra one."


def not_connected_message(label: str) -> str:
    return f"Connect “{label}” to the other steps with a line."


def _range_message(field: NodeField) -> str:
    money = field.kind == "money"
    fmt = (lambda v: f"${v:,.2f}") if money else _num
    if field.min is not None and field.max is not None:
        return f"“{field.label}” must be between {fmt(field.min)} and {fmt(field.max)}."
    if field.min is not None:
        return f"“{field.label}” must be at least {fmt(field.min)}."
    return f"“{field.label}” must be at most {fmt(field.max)}."


def value_problem(node: GraphNode, field: NodeField, v: Any) -> Problem | None:
    """A plain problem when a value of the right kind is still not allowed. None = fine (None is always Auto)."""
    if v is None:
        return None

    def bad(message: str) -> Problem:
        return Problem(node_id=node.id, field=field.key, code="bad_value", message=message)

    if field.options is not None and v not in {o.value for o in field.options}:
        return bad(f"Pick one of the offered choices for “{field.label}”.")
    if field.kind in ("number", "money"):
        if (field.min is not None and v < field.min) or (field.max is not None and v > field.max):
            return bad(_range_message(field))
        if field.key == "lora_rank" and v != int(v):
            return bad(f"“{field.label}” must be a whole number.")
    if field.kind == "model" and v != "auto" and get_model(v) is None:
        return bad(UNKNOWN_MODEL)
    if field.kind == "dataset" and not v.strip():
        return None  # treated as missing below
    if node.type == "save_hf" and field.key == "repo" and v.strip() and not REPO_ID.match(v.strip()):
        return bad(BAD_NAME)
    return None


def value(node: GraphNode | None, key: str) -> Any:
    """The node's value for `key`, or the field's default when it is missing or null (Auto)."""
    if node is None:
        return None
    v = node.config.get(key)
    if v is None:
        field = next(f for f in NODE_TYPE_BY_ID[node.type].fields if f.key == key)
        return field.default
    return v.strip() if isinstance(v, str) else v


def first_of(graph: Graph, type_: str) -> GraphNode | None:
    return next((n for n in graph.nodes if n.type == type_), None)


def compile_graph(graph: Graph) -> tuple[RunChoices | None, list[Problem]]:
    """The training choices this graph asks for, and the problems on it. Choices are None while a step is
    missing or a value is not allowed (a step with no line still gives choices, but is a problem)."""
    problems: list[Problem] = []
    by_type: dict[str, list[GraphNode]] = defaultdict(list)
    for n in graph.nodes:
        by_type[n.type].append(n)

    for t in NODE_TYPES:
        found = by_type.get(t.type, [])
        if t.required and not found:
            problems.append(Problem(code="missing_step", message=missing_message(t.label),
                                    fix=Fix(label=f"Add “{t.label}”", add_node=t.type)))
        for extra in found[t.max_count:]:
            problems.append(Problem(node_id=extra.id, code="duplicate_step", message=duplicate_message(t.label)))

    if len(graph.nodes) > 1:
        joined = {e.source for e in graph.edges} | {e.target for e in graph.edges}
        problems += [Problem(node_id=n.id, code="not_connected",
                             message=not_connected_message(NODE_TYPE_BY_ID[n.type].label))
                     for n in graph.nodes if n.id not in joined]

    for n in graph.nodes:
        for field in NODE_TYPE_BY_ID[n.type].fields:
            p = value_problem(n, field, n.config.get(field.key))
            if p:
                problems.append(p)

    data = first_of(graph, "data")
    if data is not None and not value(data, "dataset_id"):
        problems.append(Problem(node_id=data.id, field="dataset_id", code="needs_value", message=PICK_DATASET))
    hf = first_of(graph, "save_hf")
    if hf is not None and not value(hf, "repo"):
        problems.append(Problem(node_id=hf.id, field="repo", code="needs_value", message=TYPE_REPO))

    if any(p.code != "not_connected" for p in problems):
        return None, problems

    brain, teach, compute = first_of(graph, "brain"), first_of(graph, "teach"), first_of(graph, "compute")
    check, gguf = first_of(graph, "check"), first_of(graph, "save_gguf")
    try:
        choices = RunChoices(
            dataset_id=value(data, "dataset_id"),
            model_id=value(brain, "model_id") or "auto",
            effort=value(teach, "effort"),
            style=value(teach, "style"),
            speed=value(compute, "speed"),
            advanced={**{k: teach.config.get(k) for k in ADVANCED},
                      "allow_interruptible": bool(value(compute, "allow_interruptible"))},
            gguf_quant=value(gguf, "quant"),
            compare=bool(check is not None and value(check, "compare")),
        )
    except ValidationError:  # a value the registry allows but the run shapes don't: say so on the step
        return None, [*problems, Problem(node_id=teach.id, code="bad_value", message=BAD_ADVANCED)]
    return choices, problems
