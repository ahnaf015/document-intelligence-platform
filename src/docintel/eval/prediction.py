"""Shared data types for gold labels and model predictions.

``FieldPrediction``/``ContractPrediction`` are exactly what the extractor will emit in M3, so the scorer
and the extractor speak the same language. ``GoldField`` carries the CUAD answer plus its evidence spans
(used for grounding-overlap scoring).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class GoldField:
    """The gold label for one (contract, field)."""

    present: bool
    raw_value: str | None = None  # the CUAD '-Answer' string (None for clause-presence fields)
    evidence_spans: tuple[str, ...] = ()  # gold clause text spans, for grounding overlap


@dataclass(frozen=True, slots=True)
class FieldPrediction:
    """A model's prediction for one (contract, field)."""

    present: bool
    value: str | None = None  # the extracted value as a string (None for clause-presence or absent)
    evidence_quote: str | None = None  # verbatim quote the model cited as evidence
    low_confidence: bool = False  # Layer 4: repair could not ground it, but we kept it for human review
    confidence: float = 0.0  # the model's self-reported calibrated confidence (0..1) in this answer


@dataclass(slots=True)
class ContractPrediction:
    """All field predictions for one contract."""

    contract_id: str
    fields: dict[str, FieldPrediction] = field(default_factory=dict)


# A gold set is {contract_id: {field_key: GoldField}}.
GoldSet = dict[str, dict[str, "GoldField"]]


def oracle_predictions(gold_set: GoldSet) -> dict[str, ContractPrediction]:
    """Turn a gold set into perfect predictions (for testing: the scorer must give these a perfect score)."""
    out: dict[str, ContractPrediction] = {}
    for cid, fields in gold_set.items():
        preds = {
            key: FieldPrediction(
                present=g.present,
                value=g.raw_value if g.present else None,
                evidence_quote=g.evidence_spans[0] if g.evidence_spans else None,
            )
            for key, g in fields.items()
        }
        out[cid] = ContractPrediction(contract_id=cid, fields=preds)
    return out
