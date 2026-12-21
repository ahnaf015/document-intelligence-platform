"""Run extraction over a whole split and collect predictions + a per-call cost/usage ledger.

The runner is deliberately storage-agnostic: it returns plain dataclasses. The CLI decides what to do
with them (persist to DuckDB, score, render a table). Keeping it pure makes it trivial to unit-test the
end-to-end path on the mock provider.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from docintel.eval.prediction import ContractPrediction
from docintel.extract.extractor import Extractor
from docintel.validate.validator import ValidationStats


@dataclass(frozen=True, slots=True)
class CallRecord:
    """One LLM call's accounting row (one per contract for single-call extraction)."""

    contract_id: str
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    latency_s: float
    cached: bool


@dataclass(slots=True)
class RunResult:
    """Everything a run produces, before scoring/persistence."""

    predictions: dict[str, ContractPrediction] = field(default_factory=dict)
    calls: list[CallRecord] = field(default_factory=list)
    validation: ValidationStats = field(default_factory=ValidationStats)

    @property
    def total_cost_usd(self) -> float:
        return sum(c.cost_usd for c in self.calls)

    @property
    def total_latency_s(self) -> float:
        return sum(c.latency_s for c in self.calls)

    @property
    def n_contracts(self) -> int:
        return len(self.predictions)

    @property
    def n_cached(self) -> int:
        return sum(1 for c in self.calls if c.cached)

    @property
    def cost_per_contract(self) -> float:
        return self.total_cost_usd / self.n_contracts if self.n_contracts else 0.0


def run_split(
    extractor: Extractor,
    contracts: Iterable[tuple[str, str]],
    on_progress: Callable[[int, str, CallRecord], None] | None = None,
) -> RunResult:
    """Extract every (contract_id, text). ``on_progress(i, contract_id, record)`` fires after each."""
    run = RunResult()
    run.validation.mode = extractor.validator.mode.value
    for i, (contract_id, text) in enumerate(contracts):
        outcome = extractor.extract(contract_id, text)
        r = outcome.result
        record = CallRecord(
            contract_id=contract_id,
            provider=r.provider,
            model=r.model,
            prompt_tokens=r.usage.prompt_tokens,
            completion_tokens=r.usage.completion_tokens,
            cost_usd=r.cost_usd,
            latency_s=r.latency_s,
            cached=r.cached,
        )
        run.predictions[contract_id] = outcome.prediction
        run.calls.append(record)
        for verdict in outcome.verdicts:
            run.validation.add(verdict)
        if on_progress is not None:
            on_progress(i, contract_id, record)
    return run
