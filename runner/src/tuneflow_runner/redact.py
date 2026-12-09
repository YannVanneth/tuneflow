"""Scrub secret values out of everything the runner sends.

Secrets reach the runner only as environment variables whose *names* the JobSpec lists
(`token_env`, `access_key_env`, `secret_key_env`, the callback's `token_env`). The Redactor
reads those values, plus the Hugging Face token variables and every `TF_*_TOKEN`, `TF_*_KEY`
and `TF_*_SECRET`, and replaces every occurrence, raw or URL-encoded (in either hex case),
with `***`. Redact text before cutting it short: a cut can split a secret so it no longer
matches.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterable, Mapping
from typing import Any
from urllib.parse import quote, quote_plus

from tuneflow_runner.jobspec import JobSpec

MASK = "***"
# Shorter values are not real secrets, and masking them would mangle ordinary text.
MIN_SECRET_LEN = 4
# Always secret when set, whatever the JobSpec names.
ALWAYS_SECRET_ENV = ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN")
_TF_SECRET_SUFFIXES = ("_TOKEN", "_KEY", "_SECRET")
_PERCENT_ESCAPE = re.compile(r"(%[0-9A-Fa-f]{2})")


def secret_env_names(spec: JobSpec) -> list[str]:
    names = [spec.callback.token_env]
    for output in spec.outputs:
        out = output.root
        for attr in ("token_env", "access_key_env", "secret_key_env"):
            name = getattr(out, attr, None)
            if name:
                names.append(name)
    return names


def is_secret_env_name(name: str) -> bool:
    return name in ALWAYS_SECRET_ENV or (
        name.startswith("TF_") and name.endswith(_TF_SECRET_SUFFIXES)
    )


def _pattern(form: str) -> str:
    """A regex for `form` in which every %XX escape matches in either hex case."""
    parts = _PERCENT_ESCAPE.split(form)
    return "".join(
        f"(?i:{re.escape(part)})" if i % 2 else re.escape(part) for i, part in enumerate(parts)
    )


class Redactor:
    def __init__(self, secrets: Iterable[str]):
        self._forms: set[str] = set()
        self._regex: re.Pattern[str] | None = None
        self.add(secrets)

    def add(self, secrets: Iterable[str]) -> None:
        """Mask these values too from now on (e.g. tokens refreshed during the run)."""
        for value in secrets:
            if not value or len(value) < MIN_SECRET_LEN:
                continue
            self._forms.update({value, quote(value, safe=""), quote_plus(value)})
        # Longest first, so a secret containing another secret is masked whole.
        ordered = sorted(self._forms, key=len, reverse=True)
        self._regex = re.compile("|".join(_pattern(f) for f in ordered)) if ordered else None

    @classmethod
    def from_spec(cls, spec: JobSpec, environ: Mapping[str, str] | None = None) -> Redactor:
        env = os.environ if environ is None else environ
        names = [*secret_env_names(spec), *(n for n in env if is_secret_env_name(n))]
        return cls(env.get(name, "") for name in names)

    def __call__(self, text: str) -> str:
        if self._regex is None:
            return text
        return self._regex.sub(MASK, text)

    def scrub(self, value: Any) -> Any:
        """Redact every string inside nested dicts, lists and tuples."""
        if isinstance(value, str):
            return self(value)
        if isinstance(value, Mapping):
            return {self.scrub(k): self.scrub(v) for k, v in value.items()}
        if isinstance(value, list | tuple):
            return [self.scrub(v) for v in value]
        return value
