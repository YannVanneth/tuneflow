"""The model list ("Choose a brain") and the price shown before a training starts."""

from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request

from tuneflow_api.auth import CurrentUser, DbSession, Settings
from tuneflow_api.core import config
from tuneflow_api.estimator.catalog import MODELS
from tuneflow_api.estimator.service import (  # noqa: F401 - re-exported for older imports
    UNKNOWN_DATASET,
    UNKNOWN_MODEL,
    VAST_ERROR_CODES,
    VAST_UNREACHABLE,
    EstimateRefused,
    estimate_for,
)
from tuneflow_api.providers.vast.demo import DemoVast
from tuneflow_api.providers.vast.factory import get_vast_client
from tuneflow_api.providers.vast.types import VastClient
from tuneflow_api.runs.schemas import Estimate, EstimateRequest, ModelCard
from tuneflow_api.settings_service import SettingsService

router = APIRouter(prefix="/api", tags=["estimates"])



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
    try:
        return await estimate_for(db, user, settings, vast, body)
    except EstimateRefused as exc:
        raise HTTPException(400, exc.message) from None
