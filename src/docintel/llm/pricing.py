"""Token -> USD, so cost is a first-class metric next to F1 (not an afterthought).

Prices are USD per 1,000,000 tokens, list price as of 2026-Q4. They are intentionally kept in one small
table: when a run is stored we record the actual token counts, so if a price changes we can re-derive cost
historically. An unknown model costs 0 and is flagged by ``is_known`` rather than guessed.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Price:
    """USD per 1M input / output tokens."""

    input_per_m: float
    output_per_m: float


# List prices (USD / 1M tokens). Extend as models are added.
_PRICES: dict[str, Price] = {
    # OpenAI
    "gpt-4o-mini": Price(0.15, 0.60),
    "gpt-4o": Price(2.50, 10.00),
    "gpt-4.1-mini": Price(0.40, 1.60),
    "gpt-4.1": Price(2.00, 8.00),
    # Anthropic
    "claude-haiku-5-5": Price(1.00, 5.00),
    "claude-sonnet-5-6": Price(3.00, 15.00),
    "claude-sonnet-5-5": Price(3.00, 15.00),
    "claude-3-5-haiku-latest": Price(0.80, 4.00),
    "claude-3-5-sonnet-latest": Price(3.00, 15.00),
    # Mock (free, for pipeline testing)
    "mock": Price(0.0, 0.0),
}


def is_known(model: str) -> bool:
    return model in _PRICES


def cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Cost of one call. Unknown models return 0.0 (caller can check ``is_known``)."""
    price = _PRICES.get(model)
    if price is None:
        return 0.0
    return prompt_tokens / 1_000_000 * price.input_per_m + completion_tokens / 1_000_000 * price.output_per_m
