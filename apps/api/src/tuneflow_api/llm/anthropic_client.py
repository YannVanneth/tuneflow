"""Claude through the official `anthropic` SDK: one `messages.parse` call per request, with the answer's
shape given as a pydantic model (structured outputs).

- No sampling parameters, no assistant prefill and no thinking settings are sent; the model's defaults apply.
- The SDK retries rate limits and server errors itself (`max_retries`), so there is no retry loop here.
- `stop_reason == "refusal"` is checked before the output is used. `messages.parse` validates the text while
  building the response, so a refusal whose text is not JSON raises a pydantic error before we see the
  message: a small SDK middleware keeps the raw response body of the call, so the refusal (and the tokens
  that were paid for) can still be read in that case.
- SDK errors are mapped to LlmError codes, most specific first. The key never appears in an error.
"""

from __future__ import annotations

from typing import Any

import anthropic
import httpx2
import pydantic
from anthropic import AsyncAnthropic, Middleware

from tuneflow_api.llm.prices import cost_usd, price_for
from tuneflow_api.llm.types import LlmError, LlmResult, T

MAX_DETAIL = 300


def _scrub(text: str, secret: str) -> str:
    if secret:
        text = text.replace(secret, "***")
    return text[:MAX_DETAIL]


class _KeepBody(Middleware):
    """Keeps the JSON body of the last response of one call (one instance per call)."""

    def __init__(self) -> None:
        self.body: dict[str, Any] | None = None

    async def handle_async(self, request, call_next):
        response = await call_next(request)
        if response.status_code == 200:
            try:
                body = await response.json()
            except Exception:  # noqa: BLE001 - not JSON: nothing to keep, the SDK reports it
                body = None
            self.body = body if isinstance(body, dict) else None
        return response


class AnthropicClient:
    def __init__(self, *, api_key: str, model: str, price: tuple[float, float] | None = None,
                 base_url: str | None = None, http_client: httpx2.AsyncClient | None = None,
                 max_retries: int = 2, timeout: float = 300.0):
        self.model = model
        self.price = price if price is not None else price_for(model)
        self._key = api_key
        self._client = AsyncAnthropic(api_key=api_key, base_url=base_url or None, http_client=http_client,
                                      max_retries=max_retries, timeout=timeout)

    def _usage(self, body: dict[str, Any] | None) -> tuple[int, int]:
        usage = (body or {}).get("usage") or {}
        return int(usage.get("input_tokens") or 0), int(usage.get("output_tokens") or 0)

    def _error(self, code, exc: Exception) -> LlmError:
        return LlmError(code, _scrub(f"{type(exc).__name__}: {exc}", self._key))

    async def generate_json(self, *, system: str, user: str, schema: type[T], max_tokens: int = 8000) -> LlmResult[T]:
        kept = _KeepBody()
        try:
            response = await self._client.with_middleware(kept).messages.parse(
                model=self.model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_format=schema,
            )
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
            raise self._error("auth", exc) from None
        except (anthropic.NotFoundError, anthropic.BadRequestError) as exc:
            raise self._error("bad_request", exc) from None
        except anthropic.RateLimitError as exc:
            raise self._error("rate_limited", exc) from None
        except anthropic.APIStatusError as exc:
            code = "unavailable" if exc.status_code >= 500 else "unknown"
            raise self._error(code, exc) from None
        except anthropic.APIConnectionError as exc:  # includes timeouts
            raise self._error("unavailable", exc) from None
        except (pydantic.ValidationError, ValueError) as exc:
            # The text did not fit the schema. A refusal is reported as such, whatever its text.
            in_tok, out_tok = self._usage(kept.body)
            stop = (kept.body or {}).get("stop_reason")
            err = LlmError("refused" if stop == "refusal" else "invalid_output",
                           _scrub(f"stop_reason={stop}: {exc}", self._key))
            err.cost_usd = cost_usd(self.price, in_tok, out_tok)  # paid for, even though unusable
            raise err from None

        in_tok, out_tok = response.usage.input_tokens, response.usage.output_tokens
        cost = cost_usd(self.price, in_tok, out_tok)
        if response.stop_reason == "refusal":
            err = LlmError("refused", "stop_reason=refusal")
            err.cost_usd = cost
            raise err
        parsed = response.parsed_output
        if parsed is None:
            err = LlmError("invalid_output", f"no structured output (stop_reason={response.stop_reason})")
            err.cost_usd = cost
            raise err
        return LlmResult(parsed, in_tok, out_tok, cost)
