"""Check a project before it starts: its steps, the person's training file, the team limits and the price.

The canvas check and project Start both call `check_graph`, which prices the graph with the same
estimator.service.estimate_for as POST /api/runs/estimate, so the price on the Start button is the one checked.
"""

import math
from dataclasses import dataclass

from sqlalchemy.orm import Session

from tuneflow_api.autopilot import Decision
from tuneflow_api.core import config
from tuneflow_api.estimator.catalog import MODELS, get_model
from tuneflow_api.estimator.service import EstimateRefused, estimate_for
from tuneflow_api.models import Dataset, User
from tuneflow_api.providers.vast.types import VastClient
from tuneflow_api.runs.budget import available_budget_usd
from tuneflow_api.runs.create import NO_DESTINATION, money
from tuneflow_api.runs.schemas import Estimate, EstimateRequest, RunChoices
from tuneflow_api.workflows.compile import compile_graph, first_of, value
from tuneflow_api.workflows.registry import EFFORT_OPTIONS
from tuneflow_api.workflows.schemas import CheckResult, Fix, Graph, NodeStatus, Problem

NO_VAST = "Connect Vast.ai in Settings to see prices."
NO_HF_TOKEN = "Ask your admin to add a Hugging Face token in Settings."
DATASET_GONE = "We couldn't find that training file. Pick it again."
NEEDS_PAIRS = ("“Prefer better answers” needs a training file with pairs of a better and a worse answer. "
               "Pick such a file, or learn facts & answers instead.")
BUDGET_USED_UP = "Your monthly budget is used up. Ask your admin to raise it."
# Problems after which pricing is pointless (or would price something the person may not use).
NO_PRICE_CODES = {"bad_value", "needs_value", "duplicate_step"}
SMALLEST = min(MODELS, key=lambda m: m.size_b)


def over_team_limit_message(team_cap: float) -> str:
    return f"One training may spend at most {money(team_cap)}. Lower it to {money(team_cap)} or less."


def over_budget_message(high: float, cap: float, fix: str) -> str:
    return f"This training could cost up to {money(high)}, but it may spend at most {money(cap)}. {fix}"


@dataclass
class Checked:
    result: CheckResult
    choices: RunChoices | None = None
    cap_usd: float = 0.0  # the run's spend cap: the compute step's, or the team limit, within the budget left
    hf_repo: str | None = None


def _over_budget(graph: Graph, choices: RunChoices, high: float, cap: float, limit: float) -> Problem:
    """The over-budget problem, on the step whose change fixes it. A brain the person picked is never swapped
    silently: the smaller one is offered as the fix."""
    brain, teach, compute = first_of(graph, "brain"), first_of(graph, "teach"), first_of(graph, "compute")
    picked = get_model(choices.model_id)
    if picked is not None and picked.id != SMALLEST.id:
        fix = Fix(label=f"Use the “{SMALLEST.label}” brain", set_config={"model_id": SMALLEST.id})
        return Problem(node_id=brain.id, field="model_id", code="over_budget", fix=fix,
                       message=over_budget_message(high, cap, "Pick a smaller brain to make it cheaper."))
    if choices.effort != "quick":
        fix = Fix(label="Use “Quick”", set_config={"effort": "quick"})
        return Problem(node_id=teach.id, field="effort", code="over_budget", fix=fix,
                       message=over_budget_message(high, cap, "A quicker training costs less."))
    need = math.ceil(high * 2) / 2  # the money field steps by $0.50
    if need <= limit + 1e-9:
        fix = Fix(label=f"Allow up to {money(need)}", set_config={"max_spend_usd": need})
        return Problem(node_id=compute.id, field="max_spend_usd", code="over_budget", fix=fix,
                       message=over_budget_message(high, cap, "Let it spend a little more."))
    return Problem(node_id=compute.id, field="max_spend_usd", code="over_budget",
                   message=over_budget_message(high, cap, "Ask your admin to raise the limit."))


def _is_about_the_brain(sentence: str) -> bool:
    s = sentence.lower()
    return "model" in s or "brain" in s or any(m.label.lower() in s for m in MODELS)


def _statuses(graph: Graph, choices: RunChoices | None, dataset: Dataset | None, estimate: Estimate | None,
              decision: Decision | None) -> dict[str, NodeStatus]:
    out: dict[str, NodeStatus] = {}
    data, brain = first_of(graph, "data"), first_of(graph, "brain")
    teach, compute = first_of(graph, "teach"), first_of(graph, "compute")
    if data is not None and dataset is not None:
        out[data.id] = NodeStatus(summary=f"{dataset.n_examples:,} examples")
    if choices is None:
        return out
    sentences = [*(decision.explanations if decision else []), *(decision.stepped_down if decision else [])]
    if brain is not None:
        auto = choices.model_id == "auto"
        model = get_model(decision.model_id if decision else choices.model_id)
        summary = (f"Auto: {model.label}" if auto else model.label) if model else "Auto"
        out[brain.id] = NodeStatus(summary=summary, explanations=[s for s in sentences if _is_about_the_brain(s)])
    if teach is not None:
        effort = next(o.label for o in EFFORT_OPTIONS if o.value == choices.effort)
        out[teach.id] = NodeStatus(summary=effort,
                                   explanations=[s for s in sentences if not _is_about_the_brain(s)])
    if compute is not None and estimate is not None:
        out[compute.id] = NodeStatus(summary=f"{estimate.gpu_name}, up to {money(estimate.usd_high)}",
                                     explanations=list(estimate.explanations))
    return out


async def check_graph(db: Session, user: User, settings, vast: VastClient | None, graph: Graph) -> Checked:
    """Problems, step summaries and the price of a (validated) graph for this person. Rents nothing."""
    choices, problems = compile_graph(graph)
    data, teach, compute = first_of(graph, "data"), first_of(graph, "teach"), first_of(graph, "compute")

    dataset = None
    ds_id = value(data, "dataset_id")
    if ds_id:
        dataset = db.get(Dataset, ds_id)
        if dataset is None or dataset.user_id != user.id:  # someone else's file is never used, nor named
            dataset = None
            problems.append(Problem(node_id=data.id, field="dataset_id", code="bad_value", message=DATASET_GONE))
        elif teach is not None and value(teach, "style") == "preference" and dataset.format != "preference":
            problems.append(Problem(node_id=teach.id, field="style", code="bad_value", message=NEEDS_PAIRS,
                                    fix=Fix(label="Learn facts & answers instead", set_config={"style": "facts"})))

    hf = first_of(graph, "save_hf")
    hf_repo = value(hf, "repo") if hf is not None else None
    if hf is not None and not settings.get("huggingface.fallback_token"):
        problems.append(Problem(node_id=hf.id, code="not_ready", message=NO_HF_TOKEN))
    if hf is None and not config.DEMO_GPU:  # a training that saves nowhere is paid for and thrown away
        problems.append(Problem(code="missing_step", message=NO_DESTINATION,
                                fix=Fix(label="Add “Save to Hugging Face”", add_node="save_hf")))

    team_cap = float(settings.get("defaults.run_max_spend_usd"))
    available = available_budget_usd(db, user)
    chosen = value(compute, "max_spend_usd")
    if compute is not None and isinstance(chosen, (int, float)) and chosen > team_cap + 1e-9:
        problems.append(Problem(node_id=compute.id, field="max_spend_usd", code="bad_value",
                                message=over_team_limit_message(team_cap),
                                fix=Fix(label=f"Use {money(team_cap)}", set_config={"max_spend_usd": team_cap})))
    cap = round(max(0.0, min(chosen or team_cap, team_cap, available)), 2)

    estimate = None
    if choices is not None and not any(p.code in NO_PRICE_CODES for p in problems):
        if cap <= 0:
            problems.append(Problem(node_id=compute.id, code="over_budget", message=BUDGET_USED_UP))
        elif vast is None:
            problems.append(Problem(node_id=compute.id, code="not_ready", message=NO_VAST))
        else:
            body = EstimateRequest(**choices.model_dump(), max_spend_usd=cap)
            try:
                estimate = await estimate_for(db, user, settings, vast, body)
            except EstimateRefused as exc:
                problems.append(Problem(node_id=compute.id, code="not_ready", message=exc.message))
            else:
                if estimate.usd_high > cap + 1e-9:
                    problems.append(_over_budget(graph, choices, estimate.usd_high, cap, min(team_cap, available)))

    decision = estimate.decision if estimate is not None else None
    result = CheckResult(problems=problems, nodes=_statuses(graph, choices, dataset, estimate, decision),
                         estimate=estimate, decision=decision, can_start=not problems and estimate is not None)
    return Checked(result=result, choices=choices, cap_usd=cap, hf_repo=hf_repo)
