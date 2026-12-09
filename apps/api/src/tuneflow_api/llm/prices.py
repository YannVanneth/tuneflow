"""Price per million tokens (input, output) in US dollars, for cost previews and spend tracking.

Claude prices are Anthropic's first-party API rates (checked 2026-12). Other providers' models are not
listed: the admin can enter prices in Settings (llm.input_usd_per_mtok / llm.output_usd_per_mtok); until
then their cost shows as unknown (0.0) and the preview says so.
"""

PRICES_USD_PER_MTOK: dict[str, tuple[float, float]] = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
    "claude-fable-5-2": (8.00, 40.00),
}


def price_for(model: str, override: tuple[float | None, float | None] = (None, None)) -> tuple[float, float] | None:
    """(input, output) $/MTok: the admin's override when both are set, else the table, else None (unknown)."""
    if override[0] is not None and override[1] is not None:
        return (float(override[0]), float(override[1]))
    return PRICES_USD_PER_MTOK.get(model)


def cost_usd(price: tuple[float, float] | None, input_tokens: int, output_tokens: int) -> float:
    if price is None:
        return 0.0
    return round((input_tokens * price[0] + output_tokens * price[1]) / 1_000_000, 6)
