"""Turn one contract's text into a scored-ready ``ContractPrediction`` via one structured-output call.

This is the thin orchestration layer: build prompt -> (cache or provider) -> validate -> convert. It owns
no vendor knowledge and no scoring logic; it just connects the provider seam to the schema seam. The
cache check happens here so every caller (CLI, tests, the future API) benefits from it uniformly.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from docintel.eval.prediction import ContractPrediction
from docintel.extract.cache import ResponseCache
from docintel.extract.prompt import PromptVariant, build_system_prompt, build_user_prompt
from docintel.llm.base import LLMProvider, LLMResult
from docintel.obs.tracing import Tracer, noop_tracer
from docintel.schema.extraction import extraction_model, extraction_to_prediction
from docintel.validate.repair import Repairer, RepairStats
from docintel.validate.validator import FieldVerdict, GroundingMode, Validator


@dataclass(frozen=True, slots=True)
class ExtractOutcome:
    """One contract's extraction: the (possibly validated/repaired) prediction + the call records."""

    prediction: ContractPrediction
    result: LLMResult
    verdicts: tuple[FieldVerdict, ...] = ()
    repair_result: LLMResult | None = None
    repair_stats: RepairStats = field(default_factory=RepairStats)


class Extractor:
    """Runs structured extraction for one contract at a time."""

    def __init__(
        self,
        provider: LLMProvider,
        cache: ResponseCache | None = None,
        tracer: Tracer | None = None,
        validator: Validator | None = None,
        repairer: Repairer | None = None,
        prompt_variant: PromptVariant = PromptVariant.PRECISION,
        fewshot_examples: str = "",
        glossary: str = "",
    ):
        self._provider = provider
        self._cache = cache
        self._tracer = tracer or noop_tracer()
        self._validator = validator or Validator()
        self._repairer = repairer
        self._system = build_system_prompt(prompt_variant)
        self._fewshot = fewshot_examples
        self._glossary = glossary
        self._schema = extraction_model()

    @property
    def validator(self) -> Validator:
        return self._validator

    def extract(self, contract_id: str, contract_text: str) -> ExtractOutcome:
        user = build_user_prompt(contract_text, examples=self._fewshot, glossary=self._glossary)
        result = self._complete(contract_id, user)
        model = self._schema.model_validate(result.data)
        prediction = extraction_to_prediction(contract_id, model)
        # Layer 3: ground the cited quotes against the source. Runs after the cache, so re-grounding
        # a cached run is free — which is what makes the validation ablation cost nothing.
        validated = self._validator.apply(prediction, contract_text)
        prediction, verdicts = validated.prediction, validated.verdicts

        # Layer 4: in repair mode, re-ask the ungrounded fields instead of leaving them (flag) or
        # dropping them (enforce). This is the one layer that spends tokens — only on failed fields.
        repair_result: LLMResult | None = None
        repair_stats = RepairStats()
        if self._repairer is not None and self._validator.mode is GroundingMode.REPAIR:
            ungrounded = tuple(v.field_key for v in verdicts if not v.grounded)
            if ungrounded:
                outcome = self._repairer.repair(contract_id, contract_text, prediction, ungrounded)
                prediction = outcome.prediction
                repair_result = outcome.result
                repair_stats = outcome.stats

        return ExtractOutcome(
            prediction=prediction,
            result=result,
            verdicts=verdicts,
            repair_result=repair_result,
            repair_stats=repair_stats,
        )

    def _complete(self, contract_id: str, user: str) -> LLMResult:
        key: str | None = None
        if self._cache is not None:
            key = self._cache.key(
                self._provider.name,
                self._provider.model,
                self._provider.temperature,
                self._provider.max_tokens,
                self._system,
                user,
                self._schema,
            )
            hit = self._cache.get(key)
            if hit is not None:
                return hit

        with self._tracer.span(
            "extract",
            contract_id=contract_id,
            provider=self._provider.name,
            model=self._provider.model,
        ):
            result = self._provider.complete(self._system, user, self._schema)

        if self._cache is not None and key is not None:
            self._cache.put(key, result)
        return result
