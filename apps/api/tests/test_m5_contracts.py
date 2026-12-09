import json
import re
import typing
from pathlib import Path

import pytest
from sqlalchemy import inspect

from tuneflow_api import autopilot
from tuneflow_api.autopilot import AdvancedSettings, AutopilotInput, DataStats, Decision, decide
from tuneflow_api.estimator.catalog import MODELS
from tuneflow_api.runs import schemas as run_schemas
from tuneflow_api.workflows import schemas
from tuneflow_api.workflows.registry import NODE_TYPE_BY_ID, NODE_TYPES, TEMPLATES

ROOT = Path(__file__).resolve().parents[3]
TS = (ROOT / "apps/web/lib/workflow-types.ts").read_text()
RUNS_TS = (ROOT / "apps/web/lib/runs-types.ts").read_text()
REGISTRY_JSON = ROOT / "apps/web/tests/fixtures/workflow-registry.json"


def ts_fields(name: str, ts: str = TS) -> set[str]:
    m = re.search(r"export interface " + name + r"(?: extends (\w+))? \{(.*?)\n\}", ts, re.DOTALL)
    assert m, f"{name} missing"
    fields = set(re.findall(r"^\s+(\w+)\??:", m.group(2), re.MULTILINE))
    if m.group(1):
        fields |= ts_fields(m.group(1), ts)
    return fields


def ts_union(name: str, ts: str = TS) -> set[str]:
    m = re.search(r"export type " + name + r" =(.*?);", ts, re.DOTALL)
    assert m, f"{name} missing"
    return set(re.findall(r'"(\w+)"', m.group(1)))


@pytest.mark.parametrize(
    "model",
    [schemas.Option, schemas.NodeField, schemas.NodeType, schemas.Position, schemas.GraphNode, schemas.GraphEdge,
     schemas.Graph, schemas.Template, schemas.NewWorkflow, schemas.WorkflowUpdate, schemas.WorkflowSummary,
     schemas.WorkflowOut, schemas.Fix, schemas.Problem, schemas.NodeStatus, schemas.CheckRequest,
     schemas.CheckResult, schemas.StartRequest],
    ids=lambda m: m.__name__,
)
def test_workflow_ts_mirror(model):
    assert ts_fields(model.__name__) == set(model.model_fields)


@pytest.mark.parametrize("name", ["NodeTypeId", "Category", "FieldKind", "TemplateId", "ProblemCode"])
def test_workflow_ts_unions(name):
    assert ts_union(name) == set(typing.get_args(getattr(schemas, name)))


@pytest.mark.parametrize("model", [AdvancedSettings, Decision, run_schemas.RunChoices], ids=lambda m: m.__name__)
def test_autopilot_ts_mirror(model):
    assert ts_fields(model.__name__, RUNS_TS) == set(model.model_fields)


@pytest.mark.parametrize("name", ["TeachStyle", "Speed", "Method", "GgufQuant"])
def test_autopilot_ts_unions(name):
    assert ts_union(name, RUNS_TS) == set(typing.get_args(getattr(autopilot, name)))


def test_registry_is_complete_and_plain():
    assert {t.type for t in NODE_TYPES} == set(typing.get_args(schemas.NodeTypeId))
    jargon = re.compile(r"lora|epoch|learning rate|token|quant|sft|dpo", re.IGNORECASE)
    for t in NODE_TYPES:
        assert not jargon.search(t.label + t.help), t.type
        for f in t.fields:
            if f.group == "simple":
                assert not jargon.search(f.label + (f.help or "")), (t.type, f.key)
    for tpl in TEMPLATES:
        types = [n.type for n in tpl.graph.nodes]
        assert {t.type for t in NODE_TYPES if t.required} <= set(types), tpl.id
        for n in tpl.graph.nodes:
            assert set(n.config) <= {f.key for f in NODE_TYPE_BY_ID[n.type].fields}
    assert {t.id for t in TEMPLATES} == set(typing.get_args(schemas.TemplateId))


def test_registry_fixture_for_web_is_current():
    """The web's tests read this copy. Rewrites it when stale, then fails so the change gets committed."""
    data = {"node_types": [t.model_dump() for t in NODE_TYPES], "templates": [t.model_dump() for t in TEMPLATES],
            "models": [m.model_dump() for m in MODELS]}
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    if not REGISTRY_JSON.exists() or REGISTRY_JSON.read_text() != text:
        REGISTRY_JSON.write_text(text)
        pytest.fail("workflow-registry.json was out of date and has been rewritten; commit it")


def test_reference_decide_is_deterministic_and_never_auto():
    inp = AutopilotInput(budget_usd=5, data=DataStats(n_examples=600, n_tokens=200_000))
    d1, d2 = decide(inp), decide(inp)
    assert d1 == d2 and d1.model_id != "auto" and d1.model_id in {m.id for m in MODELS}
    over = decide(inp.model_copy(update={"advanced": AdvancedSettings(epochs=2, lora_rank=32)}))
    assert (over.epochs, over.lora_r) == (2, 32)


def test_new_tables_exist(app, db):
    names = set(inspect(db.get_bind()).get_table_names())
    assert {"workflows", "workflow_runs", "run_settings"} <= names


def test_new_run_accepts_auto_and_old_shape():
    old = run_schemas.NewRun(name="a", dataset_id="d", model_id="qwen-2.5-7b", effort="quick", max_spend_usd=2)
    assert old.style == "facts" and old.advanced == AdvancedSettings()
    assert run_schemas.NewRun(name="a", dataset_id="d", model_id="auto", max_spend_usd=2).model_id == "auto"


# --- AI helper (M5 Task 7) ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "model",
    [schemas.AssistantMessage, schemas.AssistantRequest, schemas.AssistantReply, schemas.DraftRequest,
     schemas.DraftReply, schemas.AddStepOp, schemas.RemoveStepOp, schemas.SetConfigOp, schemas.RenameProjectOp],
    ids=lambda m: m.__name__,
)
def test_assistant_ts_mirror(model):
    assert ts_fields(model.__name__) == set(model.model_fields)


def test_graph_op_ts_union():
    m = re.search(r"export type GraphOp =(.*?);", TS, re.DOTALL)
    assert m, "GraphOp missing"
    members = typing.get_args(typing.get_args(schemas.GraphOp)[0])
    assert set(re.findall(r"\b(\w+Op)\b", m.group(1))) == {c.__name__ for c in members}
    for c in members:  # each member's "op" is a single literal, the same in the TS interface
        op = typing.get_args(c.model_fields["op"].annotation)[0]
        body = re.search(r"export interface " + c.__name__ + r" \{(.*?)\n\}", TS, re.DOTALL).group(1)
        assert re.search(r'^\s+op: "' + op + r'";', body, re.MULTILINE), c.__name__
    assert ts_union("AssistantRole") == set(typing.get_args(schemas.AssistantRole))
