"""Pricing a training before anything is rented, shared by POST /api/runs/estimate and the project canvas check."""

from sqlalchemy.orm import Session

from tuneflow_api.estimator.catalog import get_model
from tuneflow_api.estimator.estimate import NoOfferFits, estimate_run, offer_query
from tuneflow_api.models import Dataset, User
from tuneflow_api.providers.vast.types import VastClient, VastError
from tuneflow_api.runs.errors import describe
from tuneflow_api.runs.schemas import Estimate, EstimateRequest
from tuneflow_api.settings_service import SettingsService

UNKNOWN_DATASET = "We couldn't find that training file. Upload it again, then try once more."
UNKNOWN_MODEL = "That model is not available. Pick one from the list."
VAST_UNREACHABLE = "Vast.ai could not be reached to check prices. Try again in a minute."
VAST_ERROR_CODES = {"auth": "vast_key_invalid", "insufficient_credit": "vast_low_credit"}


class EstimateRefused(Exception):
    """No price can be given; `message` is a plain sentence for the person."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


async def estimate_for(
    db: Session, user: User, settings: SettingsService, vast: VastClient | None, body: EstimateRequest
) -> Estimate:
    """The price of a training before anything is rented. Raises EstimateRefused (plain message)."""
    dataset = db.get(Dataset, body.dataset_id)
    if dataset is None or (dataset.user_id != user.id and user.role != "admin"):
        raise EstimateRefused(UNKNOWN_DATASET)
    model = get_model(body.model_id)
    if model is None:
        raise EstimateRefused(UNKNOWN_MODEL)
    if vast is None:
        raise EstimateRefused(describe("vast_not_connected").message)

    run_cap = float(settings.get("defaults.run_max_spend_usd"))
    try:
        offers = await vast.search_offers(offer_query(model, body.effort, run_cap))
    except VastError as e:
        code = VAST_ERROR_CODES.get(e.code)
        raise EstimateRefused(describe(code).message if code else VAST_UNREACHABLE) from None

    try:
        return estimate_run(db, user, dataset, model, body.effort, offers, run_cap)
    except NoOfferFits:
        raise EstimateRefused(describe("no_gpu_available").message) from None
