import pytest

from tuneflow_api.models import AppSetting
from tuneflow_api.settings_service import SettingsService, UnknownSettingError


@pytest.fixture()
def svc(app, db):
    return SettingsService(db, app.state.keys)


def test_defaults_group_prefilled(svc):
    d = svc.get_group("defaults")
    assert d["user_monthly_budget_usd"] == 20
    assert d["gguf_quant"] == "q4_k_m"


def test_secret_is_encrypted_at_rest_and_masked(svc, db):
    svc.set_group("vast", {"api_key": "vast-secret-123"})
    row = db.get(AppSetting, "vast.api_key")
    assert row.is_secret
    assert b"vast-secret-123" not in (row.value or "").encode()
    assert "vast-secret-123" not in row.ciphertext
    assert svc.get_group("vast") == {"api_key": {"is_set": True}}
    assert svc.get("vast.api_key") == "vast-secret-123"


def test_empty_secret_keeps_previous_value(svc):
    svc.set_group("vast", {"api_key": "k1"})
    svc.set_group("vast", {"api_key": ""})
    assert svc.get("vast.api_key") == "k1"


def test_unknown_field_rejected(svc):
    with pytest.raises(UnknownSettingError):
        svc.set_group("vast", {"nope": "x"})


def test_status_reports_missing_requirements(svc):
    s = svc.status()
    assert s["vast"] is False and s["llm"] is False
    svc.set_group("vast", {"api_key": "k"})
    assert svc.status()["vast"] is True


def test_undecryptable_secret_reads_as_unset(svc, db):
    db.add(AppSetting(key="vast.api_key", is_secret=True, ciphertext="gAAAAAB-not-ours"))
    db.commit()
    assert svc.get("vast.api_key") is None
    assert svc.get_group("vast") == {"api_key": {"is_set": False}}
    assert svc.status()["vast"] is False


def test_product_name_is_single_constant(app):
    from tuneflow_api.core.brand import PRODUCT_NAME

    assert PRODUCT_NAME == "TuneFlow"
    assert app.title.startswith(PRODUCT_NAME)
