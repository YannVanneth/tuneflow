"""The LLM contract the example generator is built against.

llm/anthropic_client.py implements it with the official `anthropic` SDK (`AsyncAnthropic().messages.parse`
with `output_format=<pydantic model>`; check `stop_reason == "refusal"` before reading the output;
map the SDK's typed errors, most specific first). llm/openai_client.py implements it over httpx for OpenAI
and OpenAI-compatible servers (chat completions with a JSON-schema `response_format`). Tests use
tests/fakes/llm.py. Never call a paid API in tests.
"""

from dataclasses import dataclass
from typing import Literal, Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

LlmErrorCode = Literal[
    "auth",  # key rejected
    "rate_limited",  # still limited after the SDK's own retries
    "bad_request",  # e.g. unknown model name
    "refused",  # the model declined (stop_reason "refusal")
    "invalid_output",  # the answer did not match the schema
    "unavailable",  # network / 5xx
    "unknown",
]


class LlmError(Exception):
    def __init__(self, code: LlmErrorCode, detail: str = ""):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail  # technical; never contains the API key


@dataclass(frozen=True)
class LlmResult[T: BaseModel]:
    parsed: T
    input_tokens: int
    output_tokens: int
    cost_usd: float  # from llm/prices.py; 0.0 when the price is unknown


class LlmClient(Protocol):
    model: str

    async def generate_json(
        self, *, system: str, user: str, schema: type[T], max_tokens: int = 8000
    ) -> LlmResult[T]:
        """One request whose answer must validate as `schema`. Raises LlmError."""
