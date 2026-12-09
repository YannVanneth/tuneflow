"""Pricing a training before anything is rented, shared by POST /api/runs/estimate, run creation and the project
canvas check. All three ask Autopilot through `decide_for` with the same inputs, so the price people see is the
price of what runs."""

import logging

from sqlalchemy.orm import Session

from tuneflow_api.autopilot import AUTO, AutopilotInput, DataStats, Decision, decide
from tuneflow_api.autopilot.rules import LENGTHS, STEP_DOWN_MODEL
from tuneflow_api.autopilot.stats import dataset_stats
from tuneflow_api.estimator import rank_offers, training_plan
from tuneflow_api.estimator.catalog import get_model
from tuneflow_api.estimator.estimate import (
    NoOfferFits,
    estimate_run,
    offer_usd_high,
    wide_offer_query,
)
from tuneflow_api.models import Dataset, User
from tuneflow_api.providers.vast.types import Offer, VastClient, VastError
from tuneflow_api.runs.budget import available_budget_usd
from tuneflow_api.runs.errors import describe
from tuneflow_api.runs.schemas import Estimate, EstimateRequest, RunChoices
from tuneflow_api.settings_service import SettingsService

log = logging.getLogger(__name__)

UNKNOWN_DATASET = "We couldn't find that training file. Upload it again, then try once more."
UNKNOWN_MODEL = "That model is not available. Pick one from the list."
VAST_UNREACHABLE = "Vast.ai could not be reached to check prices. Try again in a minute."
VAST_ERROR_CODES = {"auth": "vast_key_invalid", "insufficient_credit": "vast_low_credit"}


class EstimateRefused(Exception):
    """No price can be given; `message` is a plain sentence for the person."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def stats_for(dataset: Dataset) -> DataStats:
    """Autopilot's view of a training file. The counts are the stored ones (what prices use); the file adds the
    long-example length and the share of non-Latin text when it can be read."""
    fmt = dataset.format if dataset.format in ("chat", "instruction", "preference") else "chat"
    try:
        measured = dataset_stats(dataset.path, dataset.format)
    except (OSError, ValueError) as exc:
        log.info("could not measure dataset %s: %s", dataset.id, exc)
        return DataStats(n_examples=dataset.n_examples, n_tokens=dataset.n_tokens, format=fmt)
    return measured.model_copy(update={"n_examples": dataset.n_examples, "n_tokens": dataset.n_tokens})


def autopilot_input(dataset: Dataset, choices: RunChoices, budget_usd: float) -> AutopilotInput:
    return AutopilotInput(model_id=choices.model_id, effort=choices.effort, style=choices.style,
                          speed=choices.speed, budget_usd=budget_usd, data=stats_for(dataset),
                          advanced=choices.advanced)


def _candidates(inp: AutopilotInput, first: Decision) -> list:
    """Every (model, decision) the step-down may reach, to search Vast once for all of them."""
    out = [(get_model(first.model_id), first)]
    model_id = first.model_id
    while inp.model_id == AUTO and model_id in STEP_DOWN_MODEL:
        model_id = STEP_DOWN_MODEL[model_id]
        out.append((get_model(model_id), first.model_copy(update={"model_id": model_id, "method": "qlora"})))
    shortest = min(LENGTHS[0], first.max_seq_len) if inp.advanced.max_seq_len is None else first.max_seq_len
    return [(m, d.model_copy(update={"max_seq_len": shortest, "method": "qlora"})) for m, d in out]


def fits_with(offers: list[Offer], dataset: Dataset, speed: str, budget_usd: float):
    """Autopilot's `fits`: the machine the estimate would show for this decision costs at most the budget."""

    def fits(d: Decision) -> bool:
        model = get_model(d.model_id)
        plan = training_plan(model, dataset.n_examples, dataset.n_tokens, d)
        ranked = rank_offers(offers, model, dataset.n_tokens, d, epochs=plan.epochs, speed=speed)
        return bool(ranked) and offer_usd_high(ranked[0], model, dataset.n_tokens, plan.epochs) <= budget_usd + 1e-9

    return fits


async def decide_for(
    db: Session, user: User, dataset: Dataset, choices: RunChoices, run_cap_usd: float, team_cap_usd: float,
    vast: VastClient | None,
) -> tuple[Decision, list[Offer] | None]:
    """Autopilot's decision for these choices, fitted to min(the run's cap, the monthly budget left) with the
    offers Vast.ai has now. With no Vast client the decision is not fitted (no offers to price) and offers is None.
    Raises VastError when the search fails."""
    budget = min(run_cap_usd, available_budget_usd(db, user))
    inp = autopilot_input(dataset, choices, budget)
    first = decide(inp)
    if vast is None:
        return first, None
    offers = await vast.search_offers(
        wide_offer_query(_candidates(inp, first), team_cap_usd,
                         include_interruptible=choices.advanced.allow_interruptible)
    )
    return decide(inp, fits_with(offers, dataset, choices.speed, budget)), offers


def run_cap_for(body: EstimateRequest, team_cap_usd: float) -> float:
    """The cap the price is checked against: the person's own, never above the team's limit."""
    return team_cap_usd if body.max_spend_usd is None else min(body.max_spend_usd, team_cap_usd)


async def estimate_for(
    db: Session, user: User, settings: SettingsService, vast: VastClient | None, body: EstimateRequest
) -> Estimate:
    """The price of a training before anything is rented, with Autopilot's decision. Raises EstimateRefused."""
    dataset = db.get(Dataset, body.dataset_id)
    if dataset is None or (dataset.user_id != user.id and user.role != "admin"):
        raise EstimateRefused(UNKNOWN_DATASET)
    if body.model_id != AUTO and get_model(body.model_id) is None:
        raise EstimateRefused(UNKNOWN_MODEL)
    if vast is None:
        raise EstimateRefused(describe("vast_not_connected").message)

    team_cap = float(settings.get("defaults.run_max_spend_usd"))
    run_cap = run_cap_for(body, team_cap)
    try:
        decision, offers = await decide_for(db, user, dataset, body, run_cap, team_cap, vast)
    except VastError as e:
        code = VAST_ERROR_CODES.get(e.code)
        raise EstimateRefused(describe(code).message if code else VAST_UNREACHABLE) from None

    try:
        estimate = estimate_run(db, user, dataset, get_model(decision.model_id), decision, offers or [], run_cap,
                                speed=body.speed)
    except NoOfferFits:
        raise EstimateRefused(describe("no_gpu_available").message) from None
    return estimate.model_copy(update={"decision": decision})
