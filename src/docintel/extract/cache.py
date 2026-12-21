"""An on-disk response cache keyed by everything that can change the answer.

Why it exists: LLM calls cost money and are nondeterministic, so a rerun of a scored split should be
free and reproducible. The key is a hash of (provider, model, temperature, max_tokens, system, user,
schema) — change any of them and you get a genuine fresh call; change nothing and you replay the exact
bytes the model returned. Cache hits are flagged (``cached=True``) and cost $0, so cost accounting stays
honest across reruns.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path

from pydantic import BaseModel

from docintel.llm.base import LLMResult, Usage


class ResponseCache:
    """Content-addressed JSON cache under ``cache_dir``. One file per unique call."""

    def __init__(self, cache_dir: Path):
        self._dir = cache_dir

    def key(
        self,
        provider: str,
        model: str,
        temperature: float,
        max_tokens: int,
        system: str,
        user: str,
        schema: type[BaseModel],
    ) -> str:
        h = hashlib.sha256()
        schema_json = json.dumps(schema.model_json_schema(), sort_keys=True)
        for part in (provider, model, f"{temperature}", f"{max_tokens}", system, user, schema_json):
            h.update(part.encode("utf-8"))
            h.update(b"\x00")
        return h.hexdigest()

    def _path(self, key: str) -> Path:
        return self._dir / f"{key}.json"

    def get(self, key: str) -> LLMResult | None:
        path = self._path(key)
        if not path.exists():
            return None
        payload = json.loads(path.read_text(encoding="utf-8"))
        usage = Usage(**payload.pop("usage"))
        payload.pop("cached", None)
        return LLMResult(usage=usage, cached=True, **payload)

    def put(self, key: str, result: LLMResult) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        payload = asdict(result)
        payload["cached"] = False
        self._path(key).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
