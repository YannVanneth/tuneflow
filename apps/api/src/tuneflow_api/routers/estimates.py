"""The model list ("Choose a brain") and the price shown before a training starts."""

from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request

from tuneflow_api.auth import CurrentUser, DbSession, Settings
from tuneflow_api.core import config
from tuneflow_api.estimator.catalog import MODELS, get_model
from tuneflow_api.estimator.estimate import NoOfferFits, estimate_run, offer_query
from tuneflow_api.models import Dataset
from tuneflow_api.providers.vast.demo import DemoVast
from tuneflow_api.providers.vast.factory import get_vast_client
from tuneflow_api.providers.vast.types import VastClient, VastError
from tuneflow_api.runs.errors import describe
from tuneflow_api.runs.schemas import Estimate, EstimateRequest, ModelCard
from tuneflow_api.settings_service import SettingsService

router = APIRouter(prefix="/api", tags=["estimates"])

UNKNOWN_DATASET = "We couldn't find that training file. Upload it again, then try once more."
UNKNOWN_MODEL = "That model is not available. Pick one from the list."
VAST_UNREACHABLE = "Vast.ai could not be reached to check prices. Try again in a minute."
VAST_ERROR_CODES = {"auth": "vast_key_invalid", "insufficient_credit": "vast_low_credit"}


def vast_for(app: FastAPI, settings: SettingsService) -> VastClient | None:
    """The Vast.ai client for the saved key, or None when Vast.ai is not connected yet. In GPU demo mode, the
    pretend Vast.ai (no key needed, nothing rented)."""
    if config.DEMO_GPU:
        demo = getattr(app.state, "demo", None)
        return demo.vast if demo is not None else DemoVast()
    key = settings.get("vast.api_key")
    return get_vast_client(key) if key else None


def get_vast(request: Request, settings: Settings) -> VastClient | None:
    return vast_for(request.app, settings)


Vast = Annotated[VastClient | None, Depends(get_vast)]


@router.get("/models", response_model=list[ModelCard])
def list_models(_: CurrentUser) -> list[ModelCard]:
    return MODELS


@router.post("/runs/estimate", response_model=Estimate)
async def estimate(
    body: EstimateRequest, user: CurrentUser, db: DbSession, settings: Settings, vast: Vast
) -> Estimate:
    dataset = db.get(Dataset, body.dataset_id)
    if dataset is None or (dataset.user_id != user.id and user.role != "admin"):
        raise HTTPException(400, UNKNOWN_DATASET)
    model = get_model(body.model_id)
    if model is None:
        raise HTTPException(400, UNKNOWN_MODEL)
    if vast is None:
        raise HTTPException(400, describe("vast_not_connected").message)

    run_cap = float(settings.get("defaults.run_max_spend_usd"))
    try:
        offers = await vast.search_offers(offer_query(model, body.effort, run_cap))
    except VastError as e:
        code = VAST_ERROR_CODES.get(e.code)
        raise HTTPException(400, describe(code).message if code else VAST_UNREACHABLE) from None

    try:
        return estimate_run(db, user, dataset, model, body.effort, offers, run_cap)
    except NoOfferFits:
        raise HTTPException(400, describe("no_gpu_available").message) from None
