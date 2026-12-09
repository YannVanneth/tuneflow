"""Creating a training: every rule and limit checked in one place, shared by POST /api/runs and project Start."""

import logging
import secrets
from collections.abc import Awaitable, Callable

from sqlalchemy.orm import Session

from tuneflow_api.autopilot import AUTO
from tuneflow_api.core import config
from tuneflow_api.estimator.catalog import get_model
from tuneflow_api.estimator.service import decide_for
from tuneflow_api.hf_repos import RepoRefused, claim_repo
from tuneflow_api.models import Dataset, Run, RunSettings, User
from tuneflow_api.providers.vast.types import VastClient
from tuneflow_api.runs.errors import describe
from tuneflow_api.runs.lifecycle import available_budget_usd, finalize
from tuneflow_api.runs.schemas import NewRun, RunChoices
from tuneflow_api.settings_service import SettingsService

log = logging.getLogger(__name__)

Enqueue = Callable[[str, str], Awaitable[None]]
WORKER_DOWN = "The app's background worker isn't reachable right now. Wait a minute and try again."
NO_DESTINATION = "Choose where to save your trained AI before starting."
HF_NOT_SET_UP = "Saving to Hugging Face is not set up yet. Ask your admin to connect it in Settings."
DATASET_NOT_FOUND = "We couldn't find that training file. Upload it again and try once more."
MODEL_NOT_OFFERED = "That model isn't available. Pick one of the offered models."


class RunRefused(Exception):
    """A new training was refused; `message` is a plain sentence for the person."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def money(usd: float) -> str:
    return f"${usd:,.2f}"


def over_run_limit_message(team_cap: float) -> str:
    return f"The spending limit can be at most {money(team_cap)} for one training. Lower it and try again."


def over_budget_left_message(spend: float, available: float) -> str:
    return (f"This training could spend up to {money(spend)}, but only {money(available)} of your monthly budget "
            "is free. Lower the spending limit or ask your admin to raise your budget.")


async def create_run_for(db: Session, user: User, settings: SettingsService, enqueue: Enqueue, body: NewRun,
                         *, vast: VastClient | None = None) -> Run:
    """Check a new training against every rule and limit, store it with Autopilot's decision and queue it.
    Raises RunRefused (plain message).

    Autopilot decides exactly as the estimate does (estimator.service.decide_for), fitted to this run's cap with
    the offers `vast` has now, and the decision is stored (RunSettings): the run's whole lifecycle uses it and
    never asks Autopilot again. Without `vast`, or when Vast.ai does not answer, the decision is not fitted to
    the price; the worker still refuses to rent anything that could cost more than the cap."""
    if not settings.get("vast.api_key") and not config.DEMO_GPU:
        raise RunRefused(400, describe("vast_not_connected").message)
    dataset = db.get(Dataset, body.dataset_id)
    if dataset is None or dataset.user_id != user.id:
        raise RunRefused(400, DATASET_NOT_FOUND)
    if body.model_id != AUTO and get_model(body.model_id) is None:
        raise RunRefused(400, MODEL_NOT_OFFERED)
    # A run that saves nowhere is paid for and then thrown away with the machine. (Demo mode rents and
    # charges nothing, so a demo may run without a destination.)
    if not body.hf_repo and not config.DEMO_GPU:
        raise RunRefused(400, NO_DESTINATION)
    hf_token = settings.get("huggingface.fallback_token")
    if body.hf_repo and not hf_token:
        raise RunRefused(400, HF_NOT_SET_UP)
    team_cap = float(settings.get("defaults.run_max_spend_usd"))
    if body.max_spend_usd > team_cap + 1e-9:
        raise RunRefused(400, over_run_limit_message(team_cap))
    available = available_budget_usd(db, user)
    if body.max_spend_usd > available + 1e-9:
        raise RunRefused(400, over_budget_left_message(body.max_spend_usd, available))

    if body.hf_repo and not config.DEMO_GPU:  # a demo uploads nothing
        # The team token reaches many repositories: never let one person overwrite someone else's.
        try:
            await claim_repo(db, user, body.hf_repo.strip(), hf_token)
        except RepoRefused as exc:
            raise RunRefused(400, str(exc)) from None

    try:
        decision, _ = await decide_for(db, user, dataset, body, body.max_spend_usd, team_cap, vast)
    except Exception as exc:  # noqa: BLE001 - Vast.ai not answering: keep the un-fitted decision (see above)
        log.warning("could not fit Autopilot's decision to offers: %s", exc)
        decision, _ = await decide_for(db, user, dataset, body, body.max_spend_usd, team_cap, None)

    run = Run(id="run_" + secrets.token_hex(8), user_id=user.id, name=body.name.strip() or "Training",
              dataset_id=dataset.id, model_id=decision.model_id, effort=body.effort, status="queued",
              cost_cap_usd=body.max_spend_usd, hf_repo=(body.hf_repo or "").strip() or None)
    db.add(run)
    choices = RunChoices.model_validate(body.model_dump(include=set(RunChoices.model_fields)))
    db.add(RunSettings(run_id=run.id, choices_json=choices.model_dump_json(),
                       decision_json=decision.model_dump_json()))
    db.commit()
    try:
        await enqueue("start_run", run.id)
    except Exception as exc:  # noqa: BLE001 - Redis down: don't leave a run that will never start
        log.warning("could not queue run %s: %s", run.id, exc)
        finalize(db, run, "failed", "unknown", f"could not queue the job: {type(exc).__name__}")
        raise RunRefused(503, WORKER_DOWN) from None
    return run
