"""Anthropic provider using the SDK's native structured-output parse (``messages.parse``).

The current Anthropic SDK exposes ``messages.parse(output_format=<PydanticModel>)`` — the direct analog of
OpenAI's parse helper — which returns content blocks carrying a validated ``parsed_output``. This is the
same single Pydantic schema OpenAI uses, so both providers are driven from one source of truth.

Note on determinism: this SDK generation replaced the ``temperature`` knob with an ``effort`` setting, so
``temperature`` is retained only as run metadata / cache-key input and is not sent on the wire; the request
uses low effort for stable, cheap extraction. The SDK is imported lazily so the mock and the test suite
never need the ``anthropic`` package or a key.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

from docintel.llm.base import LLMResult, Usage
from docintel.llm.pricing import cost_usd

if TYPE_CHECKING:
    from anthropic import Anthropic


class AnthropicProvider:
    """Satisfies ``LLMProvider``. One native structured-output parse per ``complete`` call."""

    def __init__(self, api_key: str, model: str, temperature: float = 0.0, max_tokens: int = 4096):
        try:
            from anthropic import Anthropic
        except ImportError as e:  # pragma: no cover - exercised only without the extra installed
            raise RuntimeError("The 'anthropic' package is required for the Anthropic provider.") from e
        self.name = "anthropic"
        self.model = model
        self.temperature = temperature  # metadata / cache key only; not sent (see module docstring)
        self.max_tokens = max_tokens
        self._client: Anthropic = Anthropic(api_key=api_key)

    def complete(self, system: str, user: str, schema: type[BaseModel]) -> LLMResult:
        start = time.perf_counter()
        message = self._client.messages.parse(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_format=schema,
            output_config={"effort": "low"},
        )
        latency = time.perf_counter() - start

        parsed = _first_parsed(message.content)
        if parsed is None:
            raise RuntimeError("Anthropic returned no parsed structured output.")
        data = parsed.model_dump()

        usage = Usage(
            prompt_tokens=message.usage.input_tokens,
            completion_tokens=message.usage.output_tokens,
        )
        return LLMResult(
            data=data,
            raw_text=parsed.model_dump_json(),
            usage=usage,
            cost_usd=cost_usd(self.model, usage.prompt_tokens, usage.completion_tokens),
            latency_s=latency,
            provider=self.name,
            model=self.model,
            cached=False,
        )


def _first_parsed(content: list[Any]) -> BaseModel | None:
    """Return the first block's validated ``parsed_output`` (a Pydantic model), if any."""
    for block in content:
        parsed = getattr(block, "parsed_output", None)
        if isinstance(parsed, BaseModel):
            return parsed
    return None
