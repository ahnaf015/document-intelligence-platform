"""The response cache: stable keys, honest roundtrips, and cache-flagging."""

from __future__ import annotations

from pathlib import Path

from docintel.extract.cache import ResponseCache
from docintel.llm.base import LLMResult, Usage
from docintel.schema.extraction import extraction_model


def _result() -> LLMResult:
    return LLMResult(
        data={"parties": {"present": True, "value": "A; B", "evidence_quote": "A and B", "page": None}},
        raw_text='{"parties": {"present": true}}',
        usage=Usage(prompt_tokens=100, completion_tokens=20),
        cost_usd=0.0012,
        latency_s=0.5,
        provider="openai",
        model="gpt-4o-mini",
        cached=False,
    )


def _key(cache: ResponseCache, user: str = "u") -> str:
    return cache.key("openai", "gpt-4o-mini", 0.0, 4096, "sys", user, extraction_model())


def test_key_is_stable_and_sensitive(tmp_path: Path) -> None:
    cache = ResponseCache(tmp_path)
    assert _key(cache) == _key(cache)
    assert _key(cache, "u1") != _key(cache, "u2")


def test_miss_then_hit(tmp_path: Path) -> None:
    cache = ResponseCache(tmp_path)
    key = _key(cache)
    assert cache.get(key) is None

    cache.put(key, _result())
    hit = cache.get(key)
    assert hit is not None
    assert hit.cached is True
    assert hit.data["parties"]["value"] == "A; B"
    assert hit.usage.prompt_tokens == 100
    assert hit.cost_usd == 0.0012
