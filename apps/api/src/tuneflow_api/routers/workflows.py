"""Projects on the canvas: the step registry, goal templates, and saving, checking and starting a project.

Members see and change only their own projects; admins see all. A graph sent by the browser is untrusted:
it is validated (workflows/validate.py) before it is stored or checked, and Start checks it again from the
stored copy before anything is rented.
"""

import asyncio
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select

from tuneflow_api.auth import CurrentUser, DbSession, Settings
from tuneflow_api.llm.factory import demo_on, get_llm
from tuneflow_api.llm.types import LlmClient, LlmError
from tuneflow_api.models import Run, User, Workflow, WorkflowRun
from tuneflow_api.routers.estimates import Vast
from tuneflow_api.routers.runs import EnqueueDep
from tuneflow_api.runs.create import RunRefused, create_run_for, money
from tuneflow_api.runs.schemas import NewRun, RunSummary
from tuneflow_api.runs.views import run_summary
from tuneflow_api.workflows import assistant
from tuneflow_api.workflows.check import check_graph
from tuneflow_api.workflows.registry import NODE_TYPES, TEMPLATES
from tuneflow_api.workflows.schemas import (
    AssistantReply,
    AssistantRequest,
    CheckRequest,
    CheckResult,
    DraftReply,
    DraftRequest,
    Graph,
    NewWorkflow,
    NodeType,
    StartRequest,
    Template,
    WorkflowOut,
    WorkflowSummary,
    WorkflowUpdate,
)
from tuneflow_api.workflows.validate import GraphInvalid, validate_graph

router = APIRouter(prefix="/api", tags=["workflows"])

NOT_FOUND = "We couldn't find that project."
NO_PRICE = "We couldn't check the price right now. Try again in a minute."
PRICE_ROSE_BY = 1.05  # more than 5% above the price the person saw: ask again
SAME_START_WINDOW = timedelta(seconds=10)  # a second Start of the same graph within this returns the first run

# One Start at a time per project, so two tabs (or a double-click) cannot both pass the "already started?" check
# while the first is still asking Vast.ai for prices. The API runs as one process (docker/api: one uvicorn worker).
_start_locks: dict[str, asyncio.Lock] = {}


def get_assistant_llm(settings: Settings) -> LlmClient | None:
    """The connected AI for the AI helper; None in demo mode (the demo helper answers, for free). Tests override
    this with FakeLlm."""
    if demo_on():
        return None
    try:
        return get_llm(settings)
    except LlmError:
        raise HTTPException(400, assistant.ASSISTANT_ERRORS["llm_not_connected"]) from None


AssistantLlm = Annotated[LlmClient | None, Depends(get_assistant_llm)]


def price_rose_message(usd_high: float) -> str:
    return f"The price went up to {money(usd_high)}. Check it and press Start again."


def _graph_or_422(graph: Graph) -> Graph:
    try:
        validate_graph(graph)
    except GraphInvalid as exc:
        raise HTTPException(422, str(exc)) from None
    return graph


def _stored_graph(wf: Workflow) -> Graph:
    return Graph.model_validate_json(wf.graph_json)


def _visible(db, user: User, workflow_id: str) -> Workflow:
    wf = db.get(Workflow, workflow_id)
    if wf is None or (user.role != "admin" and wf.user_id != user.id):
        raise HTTPException(404, NOT_FOUND)
    return wf


def _runs_of(db, workflow_id: str):
    return (select(WorkflowRun, Run).join(Run, Run.id == WorkflowRun.run_id)
            .where(WorkflowRun.workflow_id == workflow_id).order_by(Run.created_at.desc(), Run.id.desc()))


def _summary_fields(db, wf: Workflow) -> dict:
    n_runs = db.scalar(select(func.count()).select_from(WorkflowRun).where(WorkflowRun.workflow_id == wf.id))
    last = db.execute(_runs_of(db, wf.id).limit(1)).first()
    owner = db.get(User, wf.user_id)
    return {"id": wf.id, "name": wf.name, "template_id": wf.template_id, "n_runs": n_runs or 0,
            "owner_name": (owner.name or owner.email) if owner else "",
            "last_run_id": last.Run.id if last else None, "created_at": _aware(wf.created_at), "updated_at": _aware(wf.updated_at)}


def _out(db, wf: Workflow) -> WorkflowOut:
    return WorkflowOut(**_summary_fields(db, wf), graph=_stored_graph(wf))


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)  # SQLite gives back naive UTC times


@router.get("/node-types", response_model=list[NodeType])
def node_types(_: CurrentUser) -> list[NodeType]:
    return NODE_TYPES


@router.get("/templates", response_model=list[Template])
def templates(_: CurrentUser) -> list[Template]:
    return TEMPLATES


@router.post("/workflows", status_code=201, response_model=WorkflowOut)
def create_workflow(body: NewWorkflow, user: CurrentUser, db: DbSession) -> WorkflowOut:
    template = next(t for t in TEMPLATES if t.id == body.template_id)
    wf = Workflow(id="wf_" + secrets.token_hex(8), user_id=user.id, name=body.name.strip() or template.label,
                  template_id=template.id, graph_json=template.graph.model_dump_json())
    db.add(wf)
    db.commit()
    return _out(db, wf)


@router.get("/workflows", response_model=list[WorkflowSummary])
def list_workflows(user: CurrentUser, db: DbSession) -> list[WorkflowSummary]:
    q = select(Workflow).order_by(Workflow.created_at.desc(), Workflow.id.desc())
    if user.role != "admin":
        q = q.where(Workflow.user_id == user.id)
    return [WorkflowSummary(**_summary_fields(db, wf)) for wf in db.scalars(q)]


@router.get("/workflows/{workflow_id}", response_model=WorkflowOut)
def get_workflow(workflow_id: str, user: CurrentUser, db: DbSession) -> WorkflowOut:
    return _out(db, _visible(db, user, workflow_id))


@router.put("/workflows/{workflow_id}", response_model=WorkflowOut)
def update_workflow(workflow_id: str, body: WorkflowUpdate, user: CurrentUser, db: DbSession) -> WorkflowOut:
    wf = _visible(db, user, workflow_id)
    if body.graph is not None:
        wf.graph_json = _graph_or_422(body.graph).model_dump_json()
    if body.name is not None:
        wf.name = body.name.strip() or wf.name
    db.commit()
    return _out(db, wf)


@router.delete("/workflows/{workflow_id}", status_code=204)
def delete_workflow(workflow_id: str, user: CurrentUser, db: DbSession) -> Response:
    db.delete(_visible(db, user, workflow_id))  # its WorkflowRun rows stay: the trainings are kept
    db.commit()
    return Response(status_code=204)


@router.post("/workflows/{workflow_id}/check", response_model=CheckResult)
async def check_workflow(workflow_id: str, body: CheckRequest, user: CurrentUser, db: DbSession,
                         settings: Settings, vast: Vast) -> CheckResult:
    wf = _visible(db, user, workflow_id)
    graph = _graph_or_422(body.graph) if body.graph is not None else _stored_graph(wf)
    return (await check_graph(db, user, settings, vast, graph)).result


@router.post("/workflows/{workflow_id}/start", status_code=201, response_model=RunSummary)
async def start_workflow(workflow_id: str, body: StartRequest, user: CurrentUser, db: DbSession,
                         settings: Settings, vast: Vast, enqueue: EnqueueDep) -> RunSummary:
    wf = _visible(db, user, workflow_id)
    lock = _start_locks.setdefault(wf.id, asyncio.Lock())
    async with lock:
        db.refresh(wf)
        # Pressed twice (double-click, two tabs): the same graph started moments ago is the same training.
        last = db.execute(_runs_of(db, wf.id).limit(1)).first()
        if (last is not None and last.WorkflowRun.graph_json == wf.graph_json
                and datetime.now(UTC) - _aware(last.Run.created_at) < SAME_START_WINDOW):
            return run_summary(db, last.Run)

        graph = _stored_graph(wf)
        try:
            validate_graph(graph)  # stored graphs were validated on save; check again before spending money
        except GraphInvalid as exc:
            raise HTTPException(409, str(exc)) from None
        checked = await check_graph(db, user, settings, vast, graph)
        result = checked.result
        if result.problems:  # the canvas shows them all; here, the first one in words
            raise HTTPException(409, result.problems[0].message)
        if result.estimate is None or checked.choices is None:
            raise HTTPException(409, NO_PRICE)
        if result.estimate.usd_high > body.seen_usd_high * PRICE_ROSE_BY + 1e-9:
            raise HTTPException(409, price_rose_message(result.estimate.usd_high))

        new_run = NewRun(**checked.choices.model_dump(), name=wf.name, max_spend_usd=checked.cap_usd,
                         hf_repo=checked.hf_repo)
        try:
            run = await create_run_for(db, user, settings, enqueue, new_run, vast=vast)
        except RunRefused as exc:
            raise HTTPException(exc.status, exc.message) from None
        db.add(WorkflowRun(run_id=run.id, workflow_id=wf.id, graph_json=wf.graph_json))
        db.commit()
        return run_summary(db, run)


@router.post("/workflows/draft", response_model=DraftReply)
async def draft_workflow(body: DraftRequest, user: CurrentUser, db: DbSession, settings: Settings,
                         llm: AssistantLlm) -> DraftReply:
    """Describe a project in your own words: the AI picks the template and fills in the steps. Nothing is saved:
    the web creates the project from the template and saves this graph."""
    try:
        return await assistant.draft(db, user, settings, llm, body.description)
    except assistant.AssistantRefused as exc:
        raise HTTPException(exc.status, exc.message) from None


@router.post("/workflows/{workflow_id}/assistant", response_model=AssistantReply)
async def ask_assistant(workflow_id: str, body: AssistantRequest, user: CurrentUser, db: DbSession,
                        settings: Settings, vast: Vast, llm: AssistantLlm) -> AssistantReply:
    """The AI helper's reply and proposed edits to the canvas as sent. Nothing is saved or started: the person
    presses Apply (the web PUTs graph_after) or Undo."""
    wf = _visible(db, user, workflow_id)
    graph = _graph_or_422(body.graph)
    try:
        reply = await assistant.assist(db, user, settings, llm, name=wf.name, graph=graph,
                                       messages=body.messages)
    except assistant.AssistantRefused as exc:
        raise HTTPException(exc.status, exc.message) from None
    if reply.graph_after is not None:
        reply.problems = (await check_graph(db, user, settings, vast, reply.graph_after)).result.problems
    return reply
