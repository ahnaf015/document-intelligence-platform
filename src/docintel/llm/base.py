"""The provider-agnostic seam: one ``complete`` call, one ``LLMResult`` shape.

OpenAI and Anthropic (and the mock) all implement ``LLMProvider``. Everything above this line — the
extractor, the runner, the DB — speaks only in ``LLMResult`` and never imports a vendor SDK. Swapping
providers is a config flag, which is exactly the portability story this project wants to demonstrate.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel


@dataclass(frozen=True, slots=True)
class Usage:
    """Token accounting for one call."""

    prompt_tokens: int
    completion_tokens: int

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


@dataclass(frozen=True, slots=True)
class LLMResult:
    """The uniform result of a structured-output call, whatever the provider."""

    data: dict[str, Any]  # the parsed JSON object (validated against the schema upstream)
    raw_text: str  # the raw JSON string the model emitted (what the cache stores)
    usage: Usage
    cost_usd: float
    latency_s: float
    provider: str
    model: str
    cached: bool = False


@runtime_checkable
class LLMProvider(Protocol):
    """A provider turns (system, user, schema) into a validated JSON object plus usage/cost."""

    name: str
    model: str
    temperature: float
    max_tokens: int

    def complete(self, system: str, user: str, schema: type[BaseModel]) -> LLMResult:
        """Run one structured-output completion. Must return JSON matching ``schema``."""
        ...
