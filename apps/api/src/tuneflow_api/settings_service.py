"""All configuration lives here (database), edited from the UI. No .env file."""

import json
from dataclasses import dataclass, field
from typing import Any

from cryptography.fernet import InvalidToken
from sqlalchemy.orm import Session

from tuneflow_api.core.instance_key import InstanceKeys
from tuneflow_api.models import AppSetting


class UnknownSettingError(ValueError):
    pass


@dataclass(frozen=True)
class Field:
    name: str
    secret: bool = False
    default: Any = None
    required: bool = False


@dataclass(frozen=True)
class Group:
    name: str
    fields: tuple[Field, ...]
    # Group counts as "configured" when every required field is set.
    optional_group: bool = False
    extra: dict = field(default_factory=dict)


GROUPS: dict[str, Group] = {
    g.name: g
    for g in (
        Group("public_url", (Field("mode", default="tunnel", required=True), Field("custom_url", default=""))),
        Group("vast", (Field("api_key", secret=True, required=True),)),
        Group(
            "llm",
            (
                Field("provider", default="anthropic", required=True),
                Field("base_url", default=""),
                Field("api_key", secret=True, required=True),
                Field("model", default="claude-haiku-5-5", required=True),
            ),
        ),
        Group(
            "google",
            (Field("client_id", required=True), Field("client_secret", secret=True, required=True)),
            optional_group=True,
        ),
        Group(
            "huggingface",
            (
                Field("client_id"),
                Field("client_secret", secret=True),
                Field("fallback_token", secret=True),
            ),
            optional_group=True,
        ),
        Group(
            "defaults",
            (
                Field("user_monthly_budget_usd", default=20),
                Field("run_max_spend_usd", default=5),
                Field("runner_image", default="ghcr.io/tuneflow/runner:latest"),
                Field("gguf_quant", default="q4_k_m"),
            ),
        ),
    )
}

SETUP_COMPLETED_KEY = "setup.completed"


class SettingsService:
    def __init__(self, db: Session, keys: InstanceKeys):
        self.db = db
        self.keys = keys

    def _group(self, name: str) -> Group:
        if name not in GROUPS:
            raise UnknownSettingError(f"Unknown settings group: {name}")
        return GROUPS[name]

    def _decrypt(self, row: AppSetting | None) -> str | None:
        """Plain value of a secret row, or None when unset or not decryptable with this
        install's key (e.g. instance.key was regenerated but the database was kept)."""
        if row is None or not row.ciphertext:
            return None
        try:
            return self.keys.fernet.decrypt(row.ciphertext.encode()).decode()
        except InvalidToken:
            return None

    def get(self, key: str) -> Any:
        group_name, field_name = key.split(".", 1)
        fld = next((f for f in self._group(group_name).fields if f.name == field_name), None)
        if fld is None:
            raise UnknownSettingError(key)
        row = self.db.get(AppSetting, key)
        if row is None:
            return fld.default
        if row.is_secret:
            return self._decrypt(row)
        return json.loads(row.value) if row.value is not None else fld.default

    def get_group(self, name: str) -> dict[str, Any]:
        """Values for display: secrets are never returned, only whether they are set."""
        out: dict[str, Any] = {}
        for f in self._group(name).fields:
            key = f"{name}.{f.name}"
            if f.secret:
                out[f.name] = {"is_set": self._decrypt(self.db.get(AppSetting, key)) is not None}
            else:
                out[f.name] = self.get(key)
        return out

    def set_group(self, name: str, values: dict[str, Any]) -> None:
        group = self._group(name)
        by_name = {f.name: f for f in group.fields}
        unknown = set(values) - set(by_name)
        if unknown:
            raise UnknownSettingError(f"Unknown fields for {name}: {sorted(unknown)}")
        for fname, val in values.items():
            f = by_name[fname]
            key = f"{name}.{fname}"
            row = self.db.get(AppSetting, key) or AppSetting(key=key, is_secret=f.secret)
            if f.secret:
                if val in (None, ""):
                    continue  # blank means "keep current"
                row.ciphertext = self.keys.fernet.encrypt(str(val).encode()).decode()
                row.value = None
            else:
                row.value = json.dumps(val)
            self.db.add(row)
        self.db.commit()

    def is_configured(self, name: str) -> bool:
        return all(self.get(f"{name}.{f.name}") not in (None, "") for f in self._group(name).fields if f.required)

    def status(self) -> dict[str, bool]:
        return {name: self.is_configured(name) for name in GROUPS}

    @property
    def setup_completed(self) -> bool:
        row = self.db.get(AppSetting, SETUP_COMPLETED_KEY)
        return bool(row and row.value and json.loads(row.value))

    def mark_setup_completed(self) -> None:
        row = self.db.get(AppSetting, SETUP_COMPLETED_KEY) or AppSetting(key=SETUP_COMPLETED_KEY)
        row.value = json.dumps(True)
        self.db.add(row)
        self.db.commit()
