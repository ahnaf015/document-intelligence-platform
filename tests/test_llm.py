"""Provider seam: mock behaviour, pricing, and the factory's guardrails."""

from __future__ import annotations

from typing import Any

import pytest

from docintel.config import Settings
from docintel.llm import MockProvider, all_absent, build_provider, cost_usd, is_known
from docintel.llm.base import LLMProvider
from docintel.schema.extraction import extraction_model


def _schema() -> Any:
    return extraction_model()


def test_mock_all_absent_returns_valid_empty_extraction() -> None:
    p = MockProvider(responder=all_absent)
    res = p.complete("sys", "user", _schema())
    assert res.cost_usd == 0.0
    assert res.provider == "mock"
    assert all(v["present"] is False for v in res.data.values())


def test_mock_responder_fields_flow_through() -> None:
    def responder(system: str, user: str) -> dict[str, Any]:
        return {"parties": {"present": True, "value": "A; B", "evidence_quote": "A and B", "page": None}}

    res = MockProvider(responder=responder).complete("s", "u", _schema())
    assert res.data["parties"]["present"] is True
    assert res.data["parties"]["value"] == "A; B"


def test_mock_satisfies_protocol() -> None:
    assert isinstance(MockProvider(), LLMProvider)


def test_pricing_known_and_unknown() -> None:
    assert is_known("gpt-4o-mini")
    assert not is_known("does-not-exist")
    assert cost_usd("gpt-4o-mini", 1_000_000, 1_000_000) == pytest.approx(0.15 + 0.60)
    assert cost_usd("does-not-exist", 1_000_000, 1_000_000) == 0.0
    assert cost_usd("mock", 10_000, 10_000) == 0.0


def test_factory_mock() -> None:
    p = build_provider("mock", Settings())
    assert p.name == "mock"


def test_factory_unknown_provider() -> None:
    with pytest.raises(ValueError, match="Unknown provider"):
        build_provider("gemini", Settings())


def test_factory_openai_without_key_raises() -> None:
    # No key -> a clear, actionable error, not a vendor stack trace.
    settings = Settings()
    settings.openai_api_key = None  # force-absent regardless of the local .env
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        build_provider("openai", settings)
