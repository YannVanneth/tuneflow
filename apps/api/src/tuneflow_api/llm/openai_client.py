"""OpenAI and OpenAI-compatible servers (vLLM, Ollama, LM Studio, ...) over httpx: chat completions with a
strict JSON-schema `response_format`. The key never appears in an error."""

from __future__ import annotations

import asyncio

import httpx
import pydantic

from tuneflow_api.llm.prices import cost_usd, price_for
from tuneflow_api.llm.types import LlmError, LlmResult, T

OPENAI_URL = "https://api.openai.com/v1"
MAX_DETAIL = 300
MAX_RETRY_WAIT = 20.0


class OpenAiClient:
    def __init__(self, *, api_key: str, model: str, base_url: str = OPENAI_URL,
                 price: tuple[float, float] | None = None, official: bool = False, max_retries: int = 2,
                 timeout: float = 300.0, http_client: httpx.AsyncClient | None = None):
        self.model = model
        self.price = price if price is not None else price_for(model)
        self._key = api_key
        self._url = base_url.rstrip("/") + "/chat/completions"
        # OpenAI's own API takes max_completion_tokens; compatible servers still expect max_tokens.
        self._official = official
        self._retries = max_retries
        self._timeout = timeout
        self._http = http_client

    def _scrub(self, text: str) -> str:
        if self._key:
            text = text.replace(self._key, "***")
        return text[:MAX_DETAIL]

    async def _post(self, body: dict) -> httpx.Response:
        headers = {"Authorization": f"Bearer {self._key}"} if self._key else {}
        attempt = 0
        while True:
            try:
                if self._http is not None:
                    r = await self._http.post(self._url, json=body, headers=headers, timeout=self._timeout)
                else:
                    async with httpx.AsyncClient(timeout=self._timeout) as http:
                        r = await http.post(self._url, json=body, headers=headers)
            except httpx.HTTPError as exc:
                if attempt < self._retries:
                    attempt += 1
                    await asyncio.sleep(2**attempt)
                    continue
                raise LlmError("unavailable", self._scrub(f"{type(exc).__name__}: {exc}")) from None
            if (r.status_code == 429 or r.status_code >= 500) and attempt < self._retries:
                attempt += 1
                try:
                    wait = float(r.headers.get("retry-after", ""))
                except ValueError:
                    wait = 2.0**attempt
                await asyncio.sleep(min(max(wait, 0.0), MAX_RETRY_WAIT))
                continue
            return r

    def _status_error(self, r: httpx.Response) -> LlmError:
        try:
            message = r.json().get("error", {}).get("message", "")
        except (ValueError, AttributeError):
            message = r.text
        detail = self._scrub(f"HTTP {r.status_code}: {message}")
        if r.status_code in (401, 403):
            return LlmError("auth", detail)
        if r.status_code in (400, 404, 422):
            return LlmError("bad_request", detail)
        if r.status_code == 429:
            return LlmError("rate_limited", detail)
        if r.status_code >= 500:
            return LlmError("unavailable", detail)
        return LlmError("unknown", detail)

    async def generate_json(self, *, system: str, user: str, schema: type[T], max_tokens: int = 8000) -> LlmResult[T]:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": schema.__name__, "schema": schema.model_json_schema(), "strict": True},
            },
            ("max_completion_tokens" if self._official else "max_tokens"): max_tokens,
        }
        r = await self._post(body)
        if r.status_code != 200:
            raise self._status_error(r)
        try:
            data = r.json()
            choice = data["choices"][0]
            message = choice.get("message") or {}
        except (ValueError, KeyError, IndexError, TypeError):
            raise LlmError("invalid_output", "the answer was not a chat completion") from None
        usage = data.get("usage") or {}
        in_tok, out_tok = int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)
        cost = cost_usd(self.price, in_tok, out_tok)
        if message.get("refusal") or choice.get("finish_reason") == "content_filter":
            err = LlmError("refused", self._scrub(f"refusal: {message.get('refusal') or 'content_filter'}"))
            err.cost_usd = cost
            raise err
        try:
            parsed = schema.model_validate_json(message.get("content") or "")
        except pydantic.ValidationError as exc:
            err = LlmError("invalid_output", self._scrub(f"finish_reason={choice.get('finish_reason')}: {exc}"))
            err.cost_usd = cost
            raise err from None
        return LlmResult(parsed, in_tok, out_tok, cost)
