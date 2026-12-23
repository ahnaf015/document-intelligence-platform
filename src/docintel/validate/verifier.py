"""A verifier/critic pass: catch *grounded* hallucinations — real quotes that don't establish the clause.

Grounding (Layer 3) confirms the cited quote is in the contract; it cannot judge whether that quote actually
*establishes* the clause the model claimed. The balanced-prompt experiment made this vivid: the model flagged
Change-of-Control everywhere with real quotes that didn't support it. The verifier closes that gap with a
second, cheap call — it reads only the clause definition and the cited quote (not the whole contract) and asks
"does this text, on its own, establish this clause?" A `false` verdict marks a likely grounded hallucination.

Scoped to clause-presence fields, where the model makes a *judgment* the quote may not back up (value fields
carry their own answer). The call is batched per contract and uses the response cache, so reruns are free.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field, create_model

from docintel.llm.base import LLMProvider, LLMResult
from docintel.obs.tracing import Tracer, noop_tracer

if TYPE_CHECKING:
    from docintel.extract.cache import ResponseCache

_SYSTEM = """You audit contract-clause extractions. For each item you get a clause type (name + \
definition) and a short quote taken from a contract and cited as evidence that the clause is present. \
Decide, FROM THE QUOTE ALONE, whether it genuinely establishes that this clause is present. Set \
established=true only when the quote's own words support the clause; set established=false when the quote \
is about something else, is too generic, or does not actually show the clause. Be strict: a \
plausible-looking but off-target quote is false."""


@dataclass(frozen=True, slots=True)
class VerifyItem:
    """One present clause-presence field to audit: its definition and the quote the model cited."""

    field_key: str
    name: str
    description: str
    quote: str


class _Verdict(BaseModel):
    established: bool = Field(description="True iff the quote establishes that this clause is present.")


def _verdict_model(keys: tuple[str, ...]) -> type[BaseModel]:
    fields: dict[str, object] = {k: (_Verdict, Field(description=f"Verdict for {k}.")) for k in keys}
    return create_model("Verdicts", **fields)  # type: ignore[call-overload,no-any-return]


def build_verify_prompt(items: tuple[VerifyItem, ...]) -> str:
    blocks = [
        f"- {it.field_key} — {it.name}: {it.description}\n    CITED QUOTE: {it.quote!r}" for it in items
    ]
    return (
        "Audit each item. For each field key, return {established: true|false}.\n\n"
        "ITEMS:\n" + "\n".join(blocks)
    )


class Verifier:
    def __init__(
        self, provider: LLMProvider, cache: ResponseCache | None = None, tracer: Tracer | None = None
    ):
        self._provider = provider
        self._cache = cache
        self._tracer = tracer or noop_tracer()

    def verify(
        self, contract_id: str, items: tuple[VerifyItem, ...]
    ) -> tuple[dict[str, bool], LLMResult | None]:
        """Return {field_key: established?} for the given items, plus the call's result (for cost)."""
        items = tuple(it for it in items if it.quote)
        if not items:
            return {}, None
        keys = tuple(it.field_key for it in items)
        schema = _verdict_model(keys)
        user = build_verify_prompt(items)
        result = self._complete(contract_id, user, schema)
        parsed = schema.model_validate(result.data).model_dump()
        return {k: bool((parsed.get(k) or {}).get("established", False)) for k in keys}, result

    def _complete(self, contract_id: str, user: str, schema: type[BaseModel]) -> LLMResult:
        key: str | None = None
        if self._cache is not None:
            key = self._cache.key(
                self._provider.name,
                self._provider.model,
                self._provider.temperature,
                self._provider.max_tokens,
                _SYSTEM,
                user,
                schema,
            )
            hit = self._cache.get(key)
            if hit is not None:
                return hit
        with self._tracer.span("verify", contract_id=contract_id, provider=self._provider.name):
            result = self._provider.complete(_SYSTEM, user, schema)
        if self._cache is not None and key is not None:
            self._cache.put(key, result)
        return result
