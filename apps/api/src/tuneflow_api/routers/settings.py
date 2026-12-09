"""Admin settings, grouped as in the setup wizard. Secret values never leave the API."""

from typing import Annotated, Any

from fastapi import APIRouter, Body, HTTPException

from tuneflow_api import connection_tests
from tuneflow_api.auth import AdminUser, CurrentUser, Settings
from tuneflow_api.schemas import TestResult
from tuneflow_api.settings_service import GROUPS, SettingsService, UnknownSettingError

router = APIRouter(prefix="/api/settings", tags=["settings"])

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
def update_settings(group: str, _: AdminUser, settings: Settings, values: Values = None):
    _check_group(group)
    values = values or {}
    _check_fields(group, values)
    try:
        settings.set_group(group, values)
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
    stored = {f.name: settings.get(f"{group}.{f.name}") for f in GROUPS[group].fields}
    merged = {**stored, **{k: v for k, v in values.items() if v not in ("", None)}}
    return tester(merged)
