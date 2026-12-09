"""All configuration lives here (database), edited from the UI. No .env file."""

import json
import math
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

from cryptography.fernet import InvalidToken
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tuneflow_api.core.instance_key import InstanceKeys
from tuneflow_api.models import AppSetting


class UnknownSettingError(ValueError):
    pass


class InvalidSettingError(ValueError):
    """A value the admin typed is not acceptable. The message is shown to them as is."""


@dataclass(frozen=True)
class Field:
    name: str
    secret: bool = False
    default: Any = None
    required: bool = False
    kind: str = "text"  # text | number | choice | url
    choices: tuple[str, ...] = ()
    label: str = ""
    # A secret is only valid together with these fields: if one of them changes and no new
    # secret is given, the stored secret is dropped instead of being sent somewhere else.
    bound_to: tuple[str, ...] = ()


@dataclass(frozen=True)
class Group:
    name: str
    fields: tuple[Field, ...]
    # Group counts as "configured" when every required field is set.
    optional_group: bool = False
    extra: dict = field(default_factory=dict)
    # Fields that must also be set for the group to count as configured, beyond the required ones.
    configured_when: tuple[str, ...] = ()


GROUPS: dict[str, Group] = {
    g.name: g
    for g in (
        Group(
            "public_url",
            (
                Field("mode", default="tunnel", required=True, kind="choice", choices=("tunnel", "custom")),
                Field("custom_url", default="", kind="url", label="Your web address"),
            ),
        ),
        Group("vast", (Field("api_key", secret=True, required=True),)),
        Group(
            "llm",
            (
                Field(
                    "provider",
                    default="anthropic",
                    required=True,
                    kind="choice",
                    choices=("anthropic", "openai", "openai_compatible"),
                ),
                Field("base_url", default="", kind="url", label="The service address"),
                Field("api_key", secret=True, required=True, bound_to=("provider", "base_url")),
                Field("model", default="claude-haiku-5-5", required=True),
                # Prices of a model llm/prices.py doesn't know (US dollars per million tokens). Optional.
                Field("input_usd_per_mtok", kind="number", label="The price of text sent to the AI"),
                Field("output_usd_per_mtok", kind="number", label="The price of text the AI writes"),
            ),
        ),
        Group(
            "google",
            (
                Field("client_id", required=True),
                Field("client_secret", secret=True, required=True, bound_to=("client_id",)),
            ),
            optional_group=True,
        ),
        Group(
            "huggingface",
            (
                Field("client_id"),
                Field("client_secret", secret=True, bound_to=("client_id",)),
                Field("fallback_token", secret=True),
            ),
            optional_group=True,
            # Runs save with the token; with no field required, the group would always look set up.
            configured_when=("fallback_token",),
        ),
        Group(
            "telegram",
            (Field("bot_token", secret=True, required=True, label="Telegram bot token"),),
            optional_group=True,
        ),
        Group(
            "defaults",
            (
                Field("user_monthly_budget_usd", default=20, kind="number", label="The monthly budget"),
                Field("run_max_spend_usd", default=5, kind="number", label="The most one training run may spend"),
                Field("runner_image", default="ghcr.io/tuneflow/runner:latest"),
                Field("gguf_quant", default="q4_k_m", kind="choice", choices=("q4_k_m", "q5_k_m", "q8_0")),
            ),
        ),
    )
}

SETUP_COMPLETED_KEY = "setup.completed"


def validate_value(f: Field, val: Any) -> Any:
    """Return the cleaned value or raise InvalidSettingError with a plain-language message."""
    label = f.label or f.name.replace("_", " ").capitalize()
    if f.secret:
        if val is None:
            return ""
        if not isinstance(val, str):
            raise InvalidSettingError(f"{label} must be text.")
        return val.strip()
    if f.kind == "number":
        if val is None and f.default is None:
            return None  # an optional number left empty
        if isinstance(val, bool) or not isinstance(val, int | float) or not math.isfinite(val) or val < 0:
            raise InvalidSettingError(f"{label} must be a number of dollars, 0 or more.")
        return val
    if f.kind == "choice":
        if val not in f.choices:
            raise InvalidSettingError(f"Choose one of the offered options for {label.lower()}.")
        return val
    if val is None:
        val = ""
    if not isinstance(val, str):
        raise InvalidSettingError(f"{label} must be text.")
    val = val.strip()
    if f.kind == "url" and val:
        try:
            parsed = urlparse(val)
            ok = parsed.scheme in ("http", "https") and bool(parsed.hostname)
        except ValueError:
            ok = False
        if not ok:
            raise InvalidSettingError(f"{label} must be a full web address, for example https://example.com")
        val = val.rstrip("/")
    return val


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

    def secrets_still_valid(self, name: str, values: dict[str, Any]) -> dict[str, bool]:
        """For each secret field: may its stored value be used together with `values`?
        False when a field it is bound to (e.g. the AI provider or address) is being changed."""
        out = {}
        for f in self._group(name).fields:
            if not f.secret:
                continue
            changed = False
            for b in f.bound_to:
                if b in values:
                    bf = next(x for x in self._group(name).fields if x.name == b)
                    try:
                        new = validate_value(bf, values[b])
                    except InvalidSettingError:
                        new = values[b]
                    if new != self.get(f"{name}.{b}"):
                        changed = True
            out[f.name] = not changed
        return out

    def set_group(self, name: str, values: dict[str, Any]) -> None:
        group = self._group(name)
        by_name = {f.name: f for f in group.fields}
        unknown = set(values) - set(by_name)
        if unknown:
            raise UnknownSettingError(f"Unknown fields for {name}: {sorted(unknown)}")
        cleaned = {fname: validate_value(by_name[fname], val) for fname, val in values.items()}
        still_valid = self.secrets_still_valid(name, cleaned)
        for f in group.fields:
            if f.secret and not still_valid[f.name] and not cleaned.get(f.name):
                row = self.db.get(AppSetting, f"{name}.{f.name}")
                if row is not None:
                    self.db.delete(row)  # its provider/address changed: never reuse it elsewhere
        for fname, val in cleaned.items():
            f = by_name[fname]
            key = f"{name}.{fname}"
            row = self.db.get(AppSetting, key) or AppSetting(key=key, is_secret=f.secret)
            if f.secret:
                if val == "":
                    continue  # blank means "keep current"
                row.ciphertext = self.keys.fernet.encrypt(str(val).encode()).decode()
                row.value = None
            else:
                row.value = json.dumps(val)
            self.db.add(row)
        self.db.commit()

    def is_configured(self, name: str) -> bool:
        group = self._group(name)
        needed = [f.name for f in group.fields if f.required] + list(group.configured_when)
        return all(self.get(f"{name}.{n}") not in (None, "") for n in needed)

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
        try:
            self.db.commit()
        except IntegrityError:
            # Another "finish setup" request inserted the row first; it can only ever say true.
            self.db.rollback()
