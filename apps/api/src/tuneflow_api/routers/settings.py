"""Admin settings, grouped as in the setup wizard. Secret values never leave the API."""

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Body, HTTPException

from tuneflow_api import connection_tests
from tuneflow_api.auth import AdminUser, CurrentUser, DbSession, Settings
from tuneflow_api.runs.lifecycle import gpu_still_rented
from tuneflow_api.schemas import TestResult
from tuneflow_api.settings_service import (
    GROUPS,
    InvalidSettingError,
    SettingsService,
    UnknownSettingError,
    validate_value,
)

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/settings", tags=["settings"])

GPU_STILL_RENTED = "Stop the running trainings first: a GPU is still rented."

Values = Annotated[dict[str, Any] | None, Body()]


def _all(settings: SettingsService) -> dict:
    return {
        "groups": {name: settings.get_group(name) for name in GROUPS},
        "status": settings.status(),
    }


def _check_group(group: str) -> None:
    if group not in GROUPS:
        raise HTTPException(404, "There is no such settings section.")


def _check_fields(group: str, values: dict[str, Any]) -> None:
    known = {f.name for f in GROUPS[group].fields}
    unknown = sorted(set(values) - known)
    if unknown:
        raise HTTPException(400, f"These settings don't belong here: {', '.join(unknown)}.")


@router.get("")
def read_settings(_: AdminUser, settings: Settings):
    return _all(settings)


@router.get("/status")
def settings_status(_: CurrentUser, settings: Settings) -> dict[str, bool]:
    return settings.status()


@router.put("/{group}")
def update_settings(group: str, _: AdminUser, settings: Settings, db: DbSession, values: Values = None):
    _check_group(group)
    values = values or {}
    _check_fields(group, values)
    if group == "vast" and gpu_still_rented(db):
        # Without the key that rented them, those machines could not be watched or shut down. A blank key
        # means "keep the current one", so only a different key is refused.
        try:
            new_key = validate_value(GROUPS["vast"].fields[0], values.get("api_key"))
        except InvalidSettingError as e:
            raise HTTPException(400, str(e)) from e
        if new_key and new_key != settings.get("vast.api_key"):
            raise HTTPException(400, GPU_STILL_RENTED)
    try:
        settings.set_group(group, values)
    except InvalidSettingError as e:
        raise HTTPException(400, str(e)) from e
    except UnknownSettingError as e:  # defensive: service-level validation
        raise HTTPException(400, "Some of these settings are not recognised.") from e
    return _all(settings)


@router.post("/{group}/test", response_model=TestResult)
def test_settings(group: str, _: AdminUser, settings: Settings, values: Values = None):
    _check_group(group)
    tester = connection_tests.TESTERS.get(group)
    if tester is None:
        raise HTTPException(404, "This section has nothing to test.")
    values = values or {}
    _check_fields(group, values)
    fields = {f.name: f for f in GROUPS[group].fields}
    try:
        given = {k: validate_value(fields[k], v) for k, v in values.items()}
    except InvalidSettingError as e:
        return {"ok": False, "message": str(e)}
    # A saved secret is only reused for the provider/address it was saved for, so switching
    # e.g. from Anthropic to another service never sends the Anthropic key there.
    reusable = settings.secrets_still_valid(group, given)
    stored = {
        name: settings.get(f"{group}.{name}")
        for name, f in fields.items()
        if not f.secret or reusable[name]
    }
    merged = {**stored, **{k: v for k, v in given.items() if v not in ("", None)}}
    for name, f in fields.items():
        if f.secret and f.required and not merged.get(name) and not reusable[name]:
            return {
                "ok": False,
                "message": "Paste the key for this service. The saved key belongs to the previous one.",
            }
    try:
        return tester(merged)
    except Exception:  # a Test button must always answer with a sentence, never crash
        log.exception("connection test for %s failed unexpectedly", group)
        return {"ok": False, "message": "Something went wrong while testing. Check the values and try again."}
