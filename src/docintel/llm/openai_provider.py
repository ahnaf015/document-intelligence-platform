"""OpenAI provider using native Structured Outputs (``response_format`` = our Pydantic model).

The SDK is imported lazily inside ``__init__`` so that importing this module — or running the mock and
the test suite — never requires the ``openai`` package or a key. Structured Outputs guarantees the
response validates against the schema, so parsing can't silently drift from what the scorer expects.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from pydantic import BaseModel

from docintel.llm.base import LLMResult, Usage
from docintel.llm.pricing import cost_usd

if TYPE_CHECKING:
    from openai import OpenAI


class OpenAIProvider:
    """Satisfies ``LLMProvider``. One structured-output chat completion per ``complete`` call."""

    def __init__(self, api_key: str, model: str, temperature: float = 0.0, max_tokens: int = 4096):
        try:
            from openai import OpenAI
        except ImportError as e:  # pragma: no cover - exercised only without the extra installed
            raise RuntimeError("The 'openai' package is required for the OpenAI provider.") from e
        self.name = "openai"
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self._client: OpenAI = OpenAI(api_key=api_key)

    def complete(self, system: str, user: str, schema: type[BaseModel]) -> LLMResult:
        start = time.perf_counter()
        completion = self._client.chat.completions.parse(
            model=self.model,
            temperature=self.temperature,
            max_completion_tokens=self.max_tokens,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            response_format=schema,
        )
        latency = time.perf_counter() - start

        message = completion.choices[0].message
        if message.parsed is None:  # refusal or no structured content
            raise RuntimeError(f"OpenAI returned no parsed output (refusal={message.refusal!r}).")
        parsed: BaseModel = message.parsed
        data = parsed.model_dump()

        u = completion.usage
        usage = Usage(
            prompt_tokens=u.prompt_tokens if u else 0,
            completion_tokens=u.completion_tokens if u else 0,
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
