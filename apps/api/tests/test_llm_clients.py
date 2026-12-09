"""LLM clients against mocked providers. No network, no paid calls.

The Claude client runs the real `anthropic` SDK. The SDK sends requests with `httpx2`, which respx does not
patch, so its HTTP client gets a transport that hands every request to a respx router (`respx_transport`):
everything above the socket (request building, retries, error classes, parsing) is the SDK's own code.
"""

import asyncio
import json

import httpx
import httpx2
import pytest
import respx
from pydantic import BaseModel, ConfigDict

from tuneflow_api.llm.anthropic_client import AnthropicClient
from tuneflow_api.llm.openai_client import OpenAiClient
from tuneflow_api.llm.types import LlmError

MESSAGES_URL = "https://api.anthropic.com/v1/messages"
KEY = "sk-ant-test-SECRET-123"


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: str


def respx_transport(router: respx.Router) -> httpx2.MockTransport:
    """An httpx2 transport that answers from a respx router (requests and responses are copied across)."""

    async def handle(request: httpx2.Request) -> httpx2.Response:
        await request.aread()
        req = httpx.Request(request.method, str(request.url), headers=list(request.headers.raw),
                            content=request.content)
        resp = await router.async_handler(req)
        await resp.aread()
        return httpx2.Response(resp.status_code, headers=list(resp.headers.raw), content=resp.content)

    return httpx2.MockTransport(handle)


def claude_message(text: str, *, stop_reason: str = "end_turn", in_tok: int = 1000, out_tok: int = 200) -> dict:
    return {
        "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-haiku-5-5",
        "content": [{"type": "text", "text": text}] if text else [],
        "stop_reason": stop_reason, "stop_sequence": None,
        "usage": {"input_tokens": in_tok, "output_tokens": out_tok},
    }


def error_body(kind: str, message: str) -> dict:
    return {"type": "error", "error": {"type": kind, "message": message}}


def make_claude(router: respx.Router) -> AnthropicClient:
    http = httpx2.AsyncClient(transport=respx_transport(router))
    return AnthropicClient(api_key=KEY, model="claude-haiku-5-5", http_client=http, max_retries=0)


def run(coro):
    return asyncio.run(coro)


def test_anthropic_client_parses_and_maps_errors():
    router = respx.Router(assert_all_mocked=True)
    route = router.post(MESSAGES_URL)

    async def go():
        llm = make_claude(router)
        route.mock(return_value=httpx.Response(200, json=claude_message('{"answer": "Paris"}')))
        r = await llm.generate_json(system="Be brief.", user="Capital of France?", schema=Answer, max_tokens=500)
        assert r.parsed == Answer(answer="Paris")
        assert (r.input_tokens, r.output_tokens) == (1000, 200)
        assert r.cost_usd == pytest.approx((1000 * 0.10 + 200 * 0.50) / 1e6)

        sent = json.loads(route.calls.last.request.content)
        assert sent["model"] == "claude-haiku-5-5" and sent["max_tokens"] == 500
        assert sent["system"] == "Be brief."
        assert sent["messages"] == [{"role": "user", "content": "Capital of France?"}]  # no assistant prefill
        assert sent["output_config"]["format"]["type"] == "json_schema"
        assert sent["output_config"]["format"]["schema"]["required"] == ["answer"]
        for banned in ("temperature", "top_p", "top_k", "thinking"):
            assert banned not in sent

        cases = [
            (401, "authentication_error", "auth"),
            (403, "permission_error", "auth"),
            (404, "not_found_error", "bad_request"),
            (400, "invalid_request_error", "bad_request"),
            (429, "rate_limit_error", "rate_limited"),
            (529, "overloaded_error", "unavailable"),
            (500, "api_error", "unavailable"),
            (409, "conflict_error", "unknown"),
        ]
        for status, kind, code in cases:
            route.mock(return_value=httpx.Response(status, json=error_body(kind, f"bad {KEY}")))
            with pytest.raises(LlmError) as err:
                await llm.generate_json(system="s", user="u", schema=Answer)
            assert err.value.code == code, (status, err.value)
            assert KEY not in str(err.value) and KEY not in err.value.detail

        route.mock(side_effect=httpx.ConnectError("boom"))
        with pytest.raises(LlmError) as err:
            await llm.generate_json(system="s", user="u", schema=Answer)
        assert err.value.code == "unavailable"

        route.mock(return_value=httpx.Response(200, json=claude_message('{"answer": 42}')))
        with pytest.raises(LlmError) as err:
            await llm.generate_json(system="s", user="u", schema=Answer)
        assert err.value.code == "invalid_output"

        route.mock(return_value=httpx.Response(200, json=claude_message('{"answer": "cut o', stop_reason="max_tokens")))
        with pytest.raises(LlmError) as err:
            await llm.generate_json(system="s", user="u", schema=Answer)
        assert err.value.code == "invalid_output"

    run(go())


def test_anthropic_refusal_maps_to_refused():
    router = respx.Router(assert_all_mocked=True)
    route = router.post(MESSAGES_URL)

    async def go():
        llm = make_claude(router)
        # A refusal whose text is not JSON at all: stop_reason is checked before the output is used.
        route.mock(return_value=httpx.Response(200, json=claude_message("I can't help with that.",
                                                                        stop_reason="refusal")))
        with pytest.raises(LlmError) as err:
            await llm.generate_json(system="s", user="u", schema=Answer)
        assert err.value.code == "refused"
        # A refusal that happens to parse is still a refusal.
        route.mock(return_value=httpx.Response(200, json=claude_message('{"answer": "x"}', stop_reason="refusal")))
        with pytest.raises(LlmError) as err:
            await llm.generate_json(system="s", user="u", schema=Answer)
        assert err.value.code == "refused"
        route.mock(return_value=httpx.Response(200, json=claude_message("", stop_reason="refusal")))
        with pytest.raises(LlmError) as err:
            await llm.generate_json(system="s", user="u", schema=Answer)
        assert err.value.code == "refused"

    run(go())


def test_anthropic_retries_rate_limits_with_the_sdk():
    router = respx.Router(assert_all_mocked=True)
    route = router.post(MESSAGES_URL)
    route.side_effect = [
        httpx.Response(429, json=error_body("rate_limit_error", "slow down"), headers={"retry-after-ms": "1"}),
        httpx.Response(200, json=claude_message('{"answer": "ok"}')),
    ]

    async def go():
        http = httpx2.AsyncClient(transport=respx_transport(router))
        llm = AnthropicClient(api_key=KEY, model="claude-haiku-5-5", http_client=http, max_retries=2)
        r = await llm.generate_json(system="s", user="u", schema=Answer)
        assert r.parsed.answer == "ok" and route.call_count == 2

    run(go())


def test_openai_compatible_json_schema():
    async def go():
        with respx.mock(assert_all_called=False) as mock:
            route = mock.post("http://llm.local:8080/v1/chat/completions")
            route.mock(return_value=httpx.Response(200, json={
                "choices": [{"message": {"role": "assistant", "content": '{"answer": "Paris"}'},
                             "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 1000, "completion_tokens": 100},
            }))
            llm = OpenAiClient(api_key=KEY, model="local-model", base_url="http://llm.local:8080/v1",
                               price=(1.0, 2.0), max_retries=0)
            r = await llm.generate_json(system="Be brief.", user="Capital?", schema=Answer, max_tokens=300)
            assert r.parsed.answer == "Paris" and (r.input_tokens, r.output_tokens) == (1000, 100)
            assert r.cost_usd == pytest.approx((1000 * 1.0 + 100 * 2.0) / 1e6)
            req = route.calls.last.request
            assert req.headers["authorization"] == f"Bearer {KEY}"
            body = json.loads(req.content)
            assert body["messages"] == [{"role": "system", "content": "Be brief."},
                                        {"role": "user", "content": "Capital?"}]
            fmt = body["response_format"]
            assert fmt["type"] == "json_schema" and fmt["json_schema"]["strict"] is True
            assert fmt["json_schema"]["schema"]["additionalProperties"] is False
            assert "temperature" not in body

            for status, code in [(401, "auth"), (404, "bad_request"), (429, "rate_limited"), (503, "unavailable")]:
                route.mock(return_value=httpx.Response(status, json={"error": {"message": f"nope {KEY}"}}))
                with pytest.raises(LlmError) as err:
                    await llm.generate_json(system="s", user="u", schema=Answer)
                assert err.value.code == code and KEY not in str(err.value)

            route.mock(return_value=httpx.Response(200, json={
                "choices": [{"message": {"role": "assistant", "content": None, "refusal": "No."},
                             "finish_reason": "stop"}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}))
            with pytest.raises(LlmError) as err:
                await llm.generate_json(system="s", user="u", schema=Answer)
            assert err.value.code == "refused"

            route.mock(return_value=httpx.Response(200, json={
                "choices": [{"message": {"role": "assistant", "content": "not json"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1}}))
            with pytest.raises(LlmError) as err:
                await llm.generate_json(system="s", user="u", schema=Answer)
            assert err.value.code == "invalid_output"

            route.mock(side_effect=httpx.ConnectError("down"))
            with pytest.raises(LlmError) as err:
                await llm.generate_json(system="s", user="u", schema=Answer)
            assert err.value.code == "unavailable"

    run(go())


def test_openai_uses_max_completion_tokens():
    async def go():
        with respx.mock() as mock:
            route = mock.post("https://api.openai.com/v1/chat/completions").mock(return_value=httpx.Response(200, json={
                "choices": [{"message": {"content": '{"answer": "a"}'}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1}}))
            llm = OpenAiClient(api_key=KEY, model="gpt-x", official=True)
            await llm.generate_json(system="s", user="u", schema=Answer, max_tokens=123)
            body = json.loads(route.calls.last.request.content)
            assert body["max_completion_tokens"] == 123 and "max_tokens" not in body

    run(go())
