"""A provider that calls no API — the reason the whole pipeline is buildable and testable before keys.

A ``MockProvider`` is given a ``responder`` that maps (system, user) -> a raw JSON object matching the
extraction schema. The default responder marks every field absent. Tests inject responders that return
gold-derived answers (to prove pipeline + scorer == 1.0) or deliberate mistakes (to prove the scorer
penalises them). The CLI uses it for a zero-cost end-to-end dry run.

Token counts are a rough ``len/4`` estimate and the cost is 0 — enough to exercise the accounting path.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

from docintel.llm.base import LLMResult, Usage

Responder = Callable[[str, str], dict[str, Any]]


def all_absent(system: str, user: str) -> dict[str, Any]:  # noqa: ARG001
    """Trivial responder: no fields present. (Schema keys are filled in by the provider.)"""
    return {}


class MockProvider:
    """In-memory provider for development and tests. Satisfies the ``LLMProvider`` protocol."""

    def __init__(self, responder: Responder = all_absent, model: str = "mock", latency_s: float = 0.0):
        self.name = "mock"
        self.model = model
        self.temperature = 0.0
        self.max_tokens = 0
        self._responder = responder
        self._latency_s = latency_s

    def complete(self, system: str, user: str, schema: type[BaseModel]) -> LLMResult:
        raw = self._responder(system, user)
        # Validate/normalise through the real schema so the mock can't emit something the
        # providers couldn't — missing keys are filled with their defaults (present=False).
        validated = schema.model_validate(_with_all_keys(schema, raw))
        data = validated.model_dump()
        raw_text = json.dumps(data, ensure_ascii=False, sort_keys=True)
        usage = Usage(prompt_tokens=len(system) + len(user) >> 2, completion_tokens=len(raw_text) >> 2)
        return LLMResult(
            data=data,
            raw_text=raw_text,
            usage=usage,
            cost_usd=0.0,
            latency_s=self._latency_s,
            provider=self.name,
            model=self.model,
            cached=False,
        )


def _with_all_keys(schema: type[BaseModel], raw: dict[str, Any]) -> dict[str, Any]:
    """Fill any field the responder omitted with an explicit 'absent' object, so validation passes."""
    absent = {"present": False, "value": None, "evidence_quote": None, "page": None, "confidence": 0.0}
    return {key: raw.get(key, absent) for key in schema.model_fields}
