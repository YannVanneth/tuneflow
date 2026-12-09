"""The LLM client for the saved settings (the `llm` group), or the demo AI in demo mode."""

from __future__ import annotations

from tuneflow_api.core import config
from tuneflow_api.llm.prices import price_for
from tuneflow_api.llm.types import LlmClient, LlmError
from tuneflow_api.settings_service import SettingsService

DEMO_MODEL = "demo"


def demo_on() -> bool:
    return config.DEMO_LLM


def llm_model(settings: SettingsService) -> str:
    return DEMO_MODEL if demo_on() else str(settings.get("llm.model") or "")


def llm_price(settings: SettingsService) -> tuple[float, float] | None:
    """(input, output) $ per million tokens; None when unknown. The demo AI is free."""
    if demo_on():
        return (0.0, 0.0)
    override = (settings.get("llm.input_usd_per_mtok"), settings.get("llm.output_usd_per_mtok"))
    return price_for(llm_model(settings), override)


def get_llm(settings: SettingsService) -> LlmClient:
    """Raises LlmError("auth") when no AI provider is connected (no key saved, or no address for a
    compatible server): callers show `llm_not_connected`."""
    if demo_on():
        from tuneflow_api.llm.demo import DemoLlm

        return DemoLlm()
    key = settings.get("llm.api_key")
    if not key:
        raise LlmError("auth", "not connected: no key saved")
    provider = settings.get("llm.provider")
    model = llm_model(settings)
    base_url = settings.get("llm.base_url") or ""
    price = llm_price(settings)
    if provider == "anthropic":
        from tuneflow_api.llm.anthropic_client import AnthropicClient

        return AnthropicClient(api_key=key, model=model, price=price, base_url=base_url or None)
    from tuneflow_api.llm.openai_client import OPENAI_URL, OpenAiClient

    if provider == "openai":
        return OpenAiClient(api_key=key, model=model, price=price, base_url=base_url or OPENAI_URL, official=True)
    if not base_url:
        raise LlmError("auth", "not connected: no address for the compatible server")
    return OpenAiClient(api_key=key, model=model, price=price, base_url=base_url)
