"""The Pydantic model the LLM must fill in — the structured-output contract.

One model, built *dynamically from the field registry* (``TARGET_FIELDS``) so the schema, the prompt,
and the scorer can never drift apart. Each target field becomes one ``ExtractedField`` sub-object:

    {present, value, evidence_quote, page}

The same ``model_json_schema()`` drives both providers: OpenAI Structured Outputs (``response_format``)
and Anthropic forced tool-use (``input_schema``). Every property is *required but nullable* — the shape
strict mode demands, and also the honest shape here: the model must make an explicit present/absent call
for every field, and cite a verbatim quote whenever it says the clause is present.

``page`` is carried from day one but is ``None`` for CUAD ``.txt`` (no page info); it earns its keep in
M5 when real PDF parsers arrive.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import BaseModel, Field, create_model

from docintel.eval.prediction import ContractPrediction, FieldPrediction
from docintel.schema.fields import TARGET_FIELDS, FieldSpec


class ExtractedField(BaseModel):
    """What the model returns for a single target field."""

    present: bool = Field(description="True iff this field/clause is actually present in THIS contract.")
    value: str | None = Field(
        default=None,
        description="The extracted value as it appears (date, party names, duration, jurisdiction, ...). "
        "Null for a clause-presence field or when the field is absent.",
    )
    evidence_quote: str | None = Field(
        default=None,
        description="A short VERBATIM quote copied from the contract that supports the answer. "
        "Null only when the field is absent.",
    )
    page: int | None = Field(
        default=None,
        description="1-based page number of the evidence, if known. Null for plain-text input.",
    )
    confidence: float = Field(
        default=0.0,
        description="Your calibrated probability from 0.0 to 1.0 that this answer is correct — both the "
        "present/absent decision AND the value. Use the full range; reserve high values for clear-cut cases.",
    )


def _build_model(fields: tuple[FieldSpec, ...]) -> type[BaseModel]:
    """Create ``ContractExtraction`` with one required ``ExtractedField`` per target field."""
    field_defs: dict[str, object] = {
        f.key: (ExtractedField, Field(description=f"{f.name}: {f.description}")) for f in fields
    }
    return create_model("ContractExtraction", **field_defs)  # type: ignore[call-overload,no-any-return]


@lru_cache(maxsize=1)
def extraction_model() -> type[BaseModel]:
    """The structured-output model for the default 16-field registry (cached)."""
    return _build_model(TARGET_FIELDS)


def extraction_submodel(keys: tuple[str, ...]) -> type[BaseModel]:
    """A structured-output model over just ``keys`` — the schema for a targeted repair call (Layer 4)."""
    fields = tuple(f for f in TARGET_FIELDS if f.key in set(keys))
    return _build_model(fields)


def extraction_to_prediction(
    contract_id: str,
    extraction: BaseModel,
    fields: tuple[FieldSpec, ...] = TARGET_FIELDS,
) -> ContractPrediction:
    """Convert a validated ``ContractExtraction`` into the scorer's ``ContractPrediction``."""
    dumped = extraction.model_dump()
    preds: dict[str, FieldPrediction] = {}
    for f in fields:
        raw = dumped.get(f.key) or {}
        present = bool(raw.get("present", False))
        preds[f.key] = FieldPrediction(
            present=present,
            value=(raw.get("value") if present else None),
            evidence_quote=raw.get("evidence_quote"),
            confidence=float(raw.get("confidence") or 0.0),
        )
    return ContractPrediction(contract_id=contract_id, fields=preds)
