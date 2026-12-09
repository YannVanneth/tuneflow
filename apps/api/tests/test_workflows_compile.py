"""Turning a canvas graph into training choices, and refusing graphs that could not come from the canvas."""

import pytest

from tuneflow_api.runs.schemas import RunChoices
from tuneflow_api.workflows.compile import compile_graph
from tuneflow_api.workflows.registry import TEMPLATES, pipeline
from tuneflow_api.workflows.schemas import Graph, GraphEdge, GraphNode, Position
from tuneflow_api.workflows.validate import GraphInvalid, validate_graph


def node(graph: Graph, type_: str) -> GraphNode:
    return next(n for n in graph.nodes if n.type == type_)


def with_dataset(graph: Graph, ds: str = "ds_1") -> Graph:
    g = graph.model_copy(deep=True)
    node(g, "data").config["dataset_id"] = ds
    return g


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda t: t.id)
def test_templates_compile_to_valid_choices(template):
    validate_graph(template.graph)
    choices, problems = compile_graph(with_dataset(template.graph))
    assert problems == []
    assert isinstance(choices, RunChoices)
    assert choices.dataset_id == "ds_1"
    assert choices.model_id == "auto"  # every template leaves the brain to Autopilot
    teach = node(template.graph, "teach").config
    assert choices.effort == teach.get("effort", "standard")
    assert choices.style == teach.get("style", "facts")
    assert choices.compare is any(n.type == "check" for n in template.graph.nodes)


def test_template_without_a_dataset_needs_one():
    choices, problems = compile_graph(TEMPLATES[0].graph)
    assert choices is None
    assert [(p.code, p.field) for p in problems] == [("needs_value", "dataset_id")]
    assert problems[0].node_id == node(TEMPLATES[0].graph, "data").id


def test_values_become_choices():
    g = pipeline(("data", {"dataset_id": "ds_9"}), ("brain", {"model_id": "qwen-2.5-7b"}),
                 ("teach", {"style": "preference", "effort": "thorough", "method": "lora", "epochs": 2,
                            "learning_rate": 0.0001, "lora_rank": 32, "max_seq_len": 4096}),
                 ("compute", {"speed": "fastest", "max_spend_usd": 4}), ("save_gguf", {"quant": "q8_0"}))
    choices, problems = compile_graph(g)
    assert problems == []
    assert choices.model_id == "qwen-2.5-7b" and choices.style == "preference" and choices.effort == "thorough"
    assert choices.speed == "fastest" and choices.gguf_quant == "q8_0" and choices.compare is False
    a = choices.advanced
    assert (a.method, a.epochs, a.learning_rate, a.lora_rank, a.max_seq_len) == ("lora", 2, 0.0001, 32, 4096)


def test_null_means_auto():
    g = pipeline(("data", {"dataset_id": "ds_9"}), ("brain", {"model_id": None}),
                 ("teach", {"effort": None, "method": None}), ("compute", {"max_spend_usd": None}))
    choices, problems = compile_graph(g)
    assert problems == []
    assert choices.model_id == "auto" and choices.effort == "standard" and choices.advanced.method is None


def test_duplicate_and_unconnected_steps():
    g = with_dataset(TEMPLATES[-1].graph)
    g.nodes.append(GraphNode(id="extra", type="brain", position=Position(x=0, y=400), config={}))
    choices, problems = compile_graph(g)
    assert choices is None
    codes = {(p.code, p.node_id) for p in problems}
    assert ("duplicate_step", "extra") in codes
    assert ("not_connected", "extra") in codes
    assert all(p.message.endswith(".") for p in problems)


@pytest.mark.parametrize(("type_", "config", "field"), [
    ("teach", {"effort": "extreme"}, "effort"),
    ("teach", {"epochs": 50}, "epochs"),
    ("teach", {"lora_rank": 6.5}, "lora_rank"),
    ("brain", {"model_id": "gpt-9"}, "model_id"),
    ("compute", {"max_spend_usd": 0.1}, "max_spend_usd"),
    ("compute", {"speed": "warp"}, "speed"),
])
def test_out_of_range_values_are_plain_problems(type_, config, field):
    g = with_dataset(TEMPLATES[-1].graph)
    node(g, type_).config.update(config)
    choices, problems = compile_graph(g)
    assert choices is None
    assert [(p.code, p.field, p.node_id) for p in problems] == [("bad_value", field, node(g, type_).id)]
    assert problems[0].message.endswith(".") and "Input should" not in problems[0].message


def test_hf_repo_must_be_owner_slash_name():
    g = with_dataset(TEMPLATES[-1].graph)
    g.nodes.append(GraphNode(id="hf", type="save_hf", position=Position(x=900, y=120), config={"repo": "no slash"}))
    g.edges.append(GraphEdge(id="e-hf", source=g.nodes[3].id, target="hf"))
    _, problems = compile_graph(g)
    assert [(p.code, p.node_id) for p in problems] == [("bad_value", "hf")]
    node(g, "save_hf").config["repo"] = None
    _, problems = compile_graph(g)
    assert [(p.code, p.node_id) for p in problems] == [("needs_value", "hf")]
    node(g, "save_hf").config["repo"] = "team/support-bot"
    _, problems = compile_graph(g)
    assert problems == []


def test_missing_required_step_offers_to_add_it():
    g = with_dataset(TEMPLATES[-1].graph)
    g.nodes = [n for n in g.nodes if n.type != "compute"]
    g.edges = [e for e in g.edges if {e.source, e.target} <= {n.id for n in g.nodes}]
    choices, problems = compile_graph(g)
    assert choices is None
    missing = [p for p in problems if p.code == "missing_step"]
    assert len(missing) == 1 and missing[0].fix.add_node == "compute" and missing[0].node_id is None


BAD_GRAPHS = {
    "extra config key": lambda g: node(g, "brain").config.update({"api_key": "x"}),
    "number as text": lambda g: node(g, "teach").config.update({"epochs": "lots"}),
    "bool as number": lambda g: node(g, "compute").config.update({"max_spend_usd": True}),
    "text as toggle": lambda g: node(g, "check").config.update({"compare": "yes"}),
    "object as value": lambda g: node(g, "brain").config.update({"model_id": {"$gt": ""}}),
    "list as value": lambda g: node(g, "teach").config.update({"effort": ["quick"]}),
    "huge text": lambda g: node(g, "data").config.update({"dataset_id": "d" * 5000}),
    "nan number": lambda g: node(g, "teach").config.update({"epochs": float("nan")}),
    "infinite position": lambda g: setattr(g.nodes[0].position, "x", float("inf")),
    "duplicate node id": lambda g: setattr(g.nodes[1], "id", g.nodes[0].id),
    "edge to nowhere": lambda g: g.edges.append(GraphEdge(id="e-x", source=g.nodes[0].id, target="ghost")),
    "edge to itself": lambda g: g.edges.append(GraphEdge(id="e-x", source=g.nodes[0].id, target=g.nodes[0].id)),
}


@pytest.mark.parametrize("change", BAD_GRAPHS.values(), ids=BAD_GRAPHS.keys())
def test_validate_refuses_graphs_the_canvas_cannot_make(change):
    g = with_dataset(TEMPLATES[0].graph)
    change(g)
    with pytest.raises(GraphInvalid) as exc:
        validate_graph(g)
    message = str(exc.value)
    assert message.endswith(".") and "api_key" not in message and "ghost" not in message


def test_budget_step_can_allow_interruptible_computers():
    g = pipeline(("data", {"dataset_id": "ds_9"}), ("brain", {}), ("teach", {}),
                 ("compute", {"allow_interruptible": True}))
    choices, problems = compile_graph(g)
    assert problems == [] and choices.advanced.allow_interruptible is True
    choices, _ = compile_graph(pipeline(("data", {"dataset_id": "ds_9"}), ("brain", {}), ("teach", {}), ("compute", {})))
    assert choices.advanced.allow_interruptible is False
