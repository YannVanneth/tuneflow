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


def test_mark_setup_completed_twice_at_once_does_not_fail(svc, db, monkeypatch):
    # Two "finish setup" requests race: the other one inserts the row after this one looked and found nothing.
    db.add(AppSetting(key="setup.completed", value="true"))
    db.commit()
    db.expunge_all()
    real_get = db.get
    monkeypatch.setattr(
        db, "get", lambda model, key, *a, **k: None if key == "setup.completed" else real_get(model, key, *a, **k)
    )
    svc.mark_setup_completed()
    monkeypatch.setattr(db, "get", real_get)
    assert svc.setup_completed
