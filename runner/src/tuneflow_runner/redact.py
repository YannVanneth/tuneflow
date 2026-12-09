"""Scrub secret values out of everything the runner sends.

Secrets reach the runner only as environment variables whose *names* the JobSpec lists
(`token_env`, `access_key_env`, `secret_key_env`, the callback's `token_env`). The Redactor
reads those values once and replaces every occurrence, raw or URL-encoded, with `***`.
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Mapping
from typing import Any
from urllib.parse import quote, quote_plus

from tuneflow_runner.jobspec import JobSpec

MASK = "***"
# Shorter values are not real secrets, and masking them would mangle ordinary text.
MIN_SECRET_LEN = 4


def secret_env_names(spec: JobSpec) -> list[str]:
    names = [spec.callback.token_env]
    for output in spec.outputs:
        out = output.root
        for attr in ("token_env", "access_key_env", "secret_key_env"):
            name = getattr(out, attr, None)
            if name:
                names.append(name)
    return names


class Redactor:
    def __init__(self, secrets: Iterable[str]):
        forms: set[str] = set()
        for value in secrets:
            if not value or len(value) < MIN_SECRET_LEN:
                continue
            forms.update({value, quote(value, safe=""), quote_plus(value)})
        # Longest first, so a secret containing another secret is masked whole.
        self._forms = sorted(forms, key=len, reverse=True)

    @classmethod
    def from_spec(cls, spec: JobSpec, environ: Mapping[str, str] | None = None) -> Redactor:
        env = os.environ if environ is None else environ
        return cls(env.get(name, "") for name in secret_env_names(spec))

    def __call__(self, text: str) -> str:
        for form in self._forms:
            if form in text:
                text = text.replace(form, MASK)
        return text

    def scrub(self, value: Any) -> Any:
        """Redact every string inside nested dicts, lists and tuples."""
        if isinstance(value, str):
            return self(value)
        if isinstance(value, Mapping):
            return {self.scrub(k): self.scrub(v) for k, v in value.items()}
        if isinstance(value, list | tuple):
            return [self.scrub(v) for v in value]
        return value
