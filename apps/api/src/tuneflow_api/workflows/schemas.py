"""Canvas API shapes. apps/web/lib/workflow-types.ts mirrors this file by hand; test_m5_contracts checks it.

A graph is a left-to-right pipeline of friendly steps ("nodes"). Each node has a `type` from the node registry
(GET /api/node-types) and a `config` whose keys are that type's field keys. A missing key or a null value means
Auto. Edges are drawn by people for readability; the order of steps comes from the node types, not the edges.
"""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, model_validator

from tuneflow_api.autopilot import Decision
from tuneflow_api.runs.schemas import Estimate

NodeTypeId = Literal["data", "brain", "teach", "compute", "check", "save_hf", "save_gguf"]
Category = Literal["data", "brain", "teach", "compute", "check", "save"]
FieldKind = Literal[
    "select",  # options
    "slider",  # options shown as stops, e.g. Quick / Standard / Thorough
    "number",  # min / max / step / unit
    "money",  # dollars
    "toggle",
    "text",
    "dataset",  # pick a training file (GET /api/datasets) or make one from documents (/data/new)
    "model",  # "auto" or a catalog model (GET /api/models)
]
TemplateId = Literal["answer_questions", "brand_voice", "support_bot", "extract_classify", "custom"]
ProblemCode = Literal[
    "missing_step",  # a required step is not on the canvas
    "duplicate_step",  # more of one step than allowed
    "not_connected",  # a step has no line to the rest
    "needs_value",  # a field must be filled in (e.g. which training file)
    "bad_value",  # a value is out of range or not allowed
    "over_budget",  # the price is more than the max spend or the monthly budget left
    "not_ready",  # something outside the canvas is missing (e.g. Vast.ai not connected, no HF token)
]


class Option(BaseModel):
    value: str
    label: str
    hint: str | None = None


class NodeField(BaseModel):
    key: str
    label: str
    help: str | None = None  # one plain sentence
    kind: FieldKind
    group: Literal["simple", "advanced"] = "simple"
    default: Any = None  # None = Auto
    auto_allowed: bool = False  # shows an "Auto" choice that stores null
    options: list[Option] | None = None
    min: float | None = None
    max: float | None = None
    step: float | None = None
    unit: str | None = None  # e.g. "examples", "$"
    placeholder: str | None = None


class NodeType(BaseModel):
    type: NodeTypeId
    category: Category
    label: str  # "Choose a brain"
    help: str  # one plain sentence
    icon: str  # a Tabler icon name, e.g. "IconBrain"
    required: bool  # the graph must contain one
    max_count: int = 1
    order: int  # left-to-right position in the pipeline (data 0 ... save 5)
    fields: list[NodeField]


class Position(BaseModel):
    x: float
    y: float


class GraphNode(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    type: NodeTypeId
    position: Position
    config: dict[str, Any] = {}


class GraphEdge(BaseModel):
    id: str = Field(min_length=1, max_length=90)
    source: str
    target: str


class Graph(BaseModel):
    nodes: list[GraphNode] = Field(default_factory=list, max_length=30)
    edges: list[GraphEdge] = Field(default_factory=list, max_length=60)


class Template(BaseModel):
    id: TemplateId
    label: str  # "Answer questions about my documents"
    hint: str
    icon: str
    graph: Graph


class NewWorkflow(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    template_id: TemplateId


class WorkflowUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    graph: Graph | None = None


class WorkflowSummary(BaseModel):
    id: str
    name: str
    template_id: TemplateId
    n_runs: int
    last_run_id: str | None = None
    owner_name: str = ""  # who made it (admins see everyone's projects)
    created_at: datetime
    updated_at: datetime


class WorkflowOut(WorkflowSummary):
    graph: Graph


class Fix(BaseModel):
    """What "Fix it for me" does. Exactly one of the two is set."""

    label: str  # button text, e.g. "Lower the number of passes"
    set_config: dict[str, Any] | None = None  # merged into the problem's node config
    add_node: NodeTypeId | None = None  # placed after the last step and connected


class Problem(BaseModel):
    node_id: str | None = None  # None = the whole project
    field: str | None = None
    code: ProblemCode
    message: str  # plain sentence, shown on the node
    fix: Fix | None = None


class NodeStatus(BaseModel):
    summary: str | None = None  # short chip on the node, e.g. "Auto: Small & cheap"
    explanations: list[str] = []  # Autopilot's sentences for this step


class CheckRequest(BaseModel):
    graph: Graph | None = None  # check this (unsaved) graph instead of the stored one


class CheckResult(BaseModel):
    problems: list[Problem]
    nodes: dict[str, NodeStatus]  # by node id
    estimate: Estimate | None = None  # None while there are blocking problems or no GPU offers
    decision: Decision | None = None
    can_start: bool


class StartRequest(BaseModel):
    seen_usd_high: float = Field(gt=0)  # the "at most" price the person saw on the Start button


# Start returns runs.schemas.RunSummary. If the price went up by more than 5% since the person saw it, it answers
# 409 with a plain message and nothing is rented.


# --- AI helper -------------------------------------------------------------------------------------------------
# People describe what they want in their own words; the AI proposes edits ("ops") to the canvas. The server checks
# every op with the same rules as PUT and drops the ones that are not allowed. Nothing is saved or started: the
# person presses Apply (the web PUTs graph_after) or Undo.

AssistantRole = Literal["user", "assistant"]


class AssistantMessage(BaseModel):
    role: AssistantRole
    content: str = Field(min_length=1, max_length=4000)


class AddStepOp(BaseModel):
    op: Literal["add_step"] = "add_step"
    type: NodeTypeId
    after: str | None = None  # placed after this step (or last) and connected
    config: dict[str, Any] = {}


class RemoveStepOp(BaseModel):
    op: Literal["remove_step"] = "remove_step"
    node_id: str


class SetConfigOp(BaseModel):
    op: Literal["set_config"] = "set_config"
    node_id: str
    config: dict[str, Any]  # merged into the step's config; null = Auto


class RenameProjectOp(BaseModel):
    op: Literal["rename_project"] = "rename_project"
    name: str = Field(min_length=1, max_length=100)


GraphOp = Annotated[AddStepOp | RemoveStepOp | SetConfigOp | RenameProjectOp, Field(discriminator="op")]


class AssistantRequest(BaseModel):
    messages: list[AssistantMessage] = Field(min_length=1, max_length=30)  # the last one is the person's
    graph: Graph  # the canvas as it is now, unsaved edits included

    @model_validator(mode="after")
    def _last_is_the_person(self) -> "AssistantRequest":
        if self.messages[-1].role != "user":
            raise ValueError("the last message must be the person's")
        return self


class AssistantReply(BaseModel):
    reply: str = Field(max_length=1200)  # plain words
    ops: list[GraphOp]  # proposed edits, may be empty
    graph_after: Graph | None = None  # the graph with the ops applied and validated; None when ops is empty
    problems: list[Problem] = []  # the check of graph_after
    cost_usd: float = 0.0


class DraftRequest(BaseModel):
    description: str = Field(min_length=3, max_length=2000)


class DraftReply(BaseModel):
    reply: str = Field(max_length=1200)
    template_id: TemplateId
    name: str = Field(min_length=1, max_length=100)
    graph: Graph
    cost_usd: float = 0.0
