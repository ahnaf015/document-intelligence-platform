"""Layer 4 — repair: re-ask the model about just the fields whose citation didn't ground.

When grounding (Layer 3) finds a present field whose quote isn't in the contract, ``enforce`` simply
drops it — which costs recall when the field was actually correct but merely paraphrased. Repair does the
more careful thing: one targeted follow-up call naming those fields and why they were rejected, then
re-grounds the answer and resolves each field to exactly one of:

- **recovered** — now present with a quote that grounds. Recall saved, precision kept.
- **flipped absent** — the model backed off to present=false. A clean self-correction.
- **low-confidence** — still present, still ungrounded: we keep it (recall preserved) but flag it, so a
  human reviews it instead of trusting it silently. *Nothing is dropped without being surfaced.*

The repair call goes through the same response cache as the first pass, so re-running a repaired run is
free. Repair is the only validation layer that spends tokens, and only on the handful of fields that failed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from pydantic import BaseModel

from docintel.eval.prediction import ContractPrediction, FieldPrediction
from docintel.llm.base import LLMProvider, LLMResult
from docintel.obs.tracing import Tracer, noop_tracer
from docintel.schema.extraction import extraction_submodel
from docintel.schema.fields import TARGET_FIELDS
from docintel.validate.grounding import GROUNDING_MIN, grounding_score, prepare_source

# Imported lazily inside methods to break the extract <-> validate package import cycle
# (extract.extractor imports validate.repair, and these live in extract).
if TYPE_CHECKING:
    from docintel.extract.cache import ResponseCache

_SPEC_BY_KEY = {f.key: f for f in TARGET_FIELDS}


@dataclass(slots=True)
class RepairStats:
    """What repair did across a run."""

    n_targeted: int = 0  # ungrounded fields sent back to the model
    n_recovered: int = 0  # returned present AND now grounded
    n_flipped_absent: int = 0  # model self-corrected to present=false
    n_low_confidence: int = 0  # still ungrounded; kept and flagged for review
    n_repair_calls: int = 0  # follow-up LLM calls made

    def merge(self, other: RepairStats) -> None:
        self.n_targeted += other.n_targeted
        self.n_recovered += other.n_recovered
        self.n_flipped_absent += other.n_flipped_absent
        self.n_low_confidence += other.n_low_confidence
        self.n_repair_calls += other.n_repair_calls


@dataclass(frozen=True, slots=True)
class RepairOutcome:
    """The repaired prediction, the follow-up call's result (for cost accounting), and the stats."""

    prediction: ContractPrediction
    result: LLMResult | None = None
    stats: RepairStats = field(default_factory=RepairStats)


class Repairer:
    """Runs one targeted repair call for a contract's ungrounded fields."""

    def __init__(
        self,
        provider: LLMProvider,
        cache: ResponseCache | None = None,
        tracer: Tracer | None = None,
        minimum: float = GROUNDING_MIN,
    ):
        from docintel.extract.prompt import build_system_prompt

        self._provider = provider
        self._cache = cache
        self._tracer = tracer or noop_tracer()
        self._min = minimum
        self._system = build_system_prompt()

    def repair(
        self,
        contract_id: str,
        contract_text: str,
        prediction: ContractPrediction,
        ungrounded_keys: tuple[str, ...],
    ) -> RepairOutcome:
        from docintel.extract.prompt import RepairTarget, build_repair_prompt

        keys = tuple(k for k in ungrounded_keys if k in prediction.fields and k in _SPEC_BY_KEY)
        if not keys:
            return RepairOutcome(prediction=prediction)

        targets = tuple(
            RepairTarget(
                spec=_SPEC_BY_KEY[k],
                prev_value=prediction.fields[k].value,
                prev_quote=prediction.fields[k].evidence_quote,
            )
            for k in keys
        )
        schema = extraction_submodel(keys)
        user = build_repair_prompt(contract_text, targets)
        result = self._complete(contract_id, user, schema)
        repaired = schema.model_validate(result.data).model_dump()

        source_norm, source_tokens = prepare_source(contract_text)
        new_fields = dict(prediction.fields)
        stats = RepairStats(n_targeted=len(keys), n_repair_calls=1)

        for k in keys:
            ans = repaired.get(k) or {}
            if not ans.get("present", False):
                new_fields[k] = FieldPrediction(present=False, value=None, evidence_quote=None)
                stats.n_flipped_absent += 1
                continue
            quote = ans.get("evidence_quote")
            score = grounding_score(quote, source_norm, source_tokens)
            if score >= self._min:
                new_fields[k] = FieldPrediction(
                    present=True, value=ans.get("value"), evidence_quote=quote
                )
                stats.n_recovered += 1
            else:
                new_fields[k] = FieldPrediction(
                    present=True,
                    value=ans.get("value"),
                    evidence_quote=quote,
                    low_confidence=True,
                )
                stats.n_low_confidence += 1

        return RepairOutcome(
            prediction=ContractPrediction(contract_id=contract_id, fields=new_fields),
            result=result,
            stats=stats,
        )

    def _complete(self, contract_id: str, user: str, schema: type[BaseModel]) -> LLMResult:
        key: str | None = None
        if self._cache is not None:
            key = self._cache.key(
                self._provider.name,
                self._provider.model,
                self._provider.temperature,
                self._provider.max_tokens,
                self._system,
                user,
                schema,
            )
            hit = self._cache.get(key)
            if hit is not None:
                return hit
        with self._tracer.span(
            "repair", contract_id=contract_id, provider=self._provider.name, model=self._provider.model
        ):
            result = self._provider.complete(self._system, user, schema)
        if self._cache is not None and key is not None:
            self._cache.put(key, result)
        return result
