"""An in-memory LLM for tests. Implements llm.types.LlmClient and records every request.

    llm = FakeLlm(lambda schema, system, user: schema.model_validate({...}))
    llm.fail_next(LlmError("rate_limited"))
"""

from __future__ import annotations

from collections.abc import Callable

from pydantic import BaseModel

from tuneflow_api.llm.prices import cost_usd, price_for
from tuneflow_api.llm.types import LlmError, LlmResult

Responder = Callable[[type[BaseModel], str, str], BaseModel]


class FakeLlm:
    def __init__(self, responder: Responder, model: str = "claude-haiku-5-5"):
        self.responder = responder
        self.model = model
        self.requests: list[dict] = []
        self._fail: list[LlmError] = []

    def fail_next(self, exc: LlmError) -> None:
        self._fail.append(exc)

    async def generate_json(self, *, system, user, schema, max_tokens=8000):
        self.requests.append({"system": system, "user": user, "schema": schema.__name__, "max_tokens": max_tokens})
        if self._fail:
            raise self._fail.pop(0)
        parsed = self.responder(schema, system, user)
        if not isinstance(parsed, schema):
            parsed = schema.model_validate(parsed)
        in_tok = (len(system) + len(user)) // 4
        out_tok = len(parsed.model_dump_json()) // 4
        return LlmResult(parsed, in_tok, out_tok, cost_usd(price_for(self.model), in_tok, out_tok))
