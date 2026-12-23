"""Few-shot exemplars mined from the reserved `pool310` split.

Zero-shot leaves the hard/rare clauses under-recalled — the model hasn't been shown what, say, an Uncapped
Liability clause looks like. This mines one worked example per field from the held-out pool (a real gold
evidence span → its correct answer) and renders a compact block to prepend to the prompt. Using `pool310`
keeps dev and test clean: the examples never come from the data we score on.

Kept deliberately small — one short example per field — so it demonstrates each clause without ballooning the
per-contract token cost, which is the whole reason blanket full-contract few-shot is the wrong shape here.
"""

from __future__ import annotations

from dataclasses import dataclass

from docintel.data.cuad import ContractRecord
from docintel.eval.gold import build_gold_set
from docintel.eval.prediction import GoldField
from docintel.schema import TARGET_FIELDS, FieldSpec, FieldType

_MAX_SPAN = 180  # characters of example evidence text to show


@dataclass(frozen=True, slots=True)
class Exemplar:
    spec: FieldSpec
    span: str
    answer: str  # what the model should have produced for this example


def _answer_for(spec: FieldSpec, g: GoldField) -> str:
    if spec.field_type is FieldType.CLAUSE_PRESENCE:
        return "present=true"
    return f'present=true, value="{(g.raw_value or "").strip()}"'


def mine_exemplars(
    pool: list[ContractRecord], fields: tuple[FieldSpec, ...] = TARGET_FIELDS
) -> list[Exemplar]:
    """One exemplar per field: the first pool contract where it is present with a usable evidence span."""
    gold = build_gold_set(pool, fields)
    out: list[Exemplar] = []
    for spec in fields:
        for rec in pool:
            g = gold[rec.contract_id][spec.key]
            if not g.present or not g.evidence_spans:
                continue
            span = " ".join(g.evidence_spans[0].split())[:_MAX_SPAN]
            if not span:
                continue
            if spec.field_type is not FieldType.CLAUSE_PRESENCE and not (g.raw_value or "").strip():
                continue
            out.append(Exemplar(spec=spec, span=span, answer=_answer_for(spec, g)))
            break
    return out


def build_examples_block(exemplars: list[Exemplar]) -> str:
    """Render the exemplars as an illustrative block (clearly marked as NOT the contract under extraction)."""
    if not exemplars:
        return ""
    lines = [
        f'- {e.spec.key} ({e.spec.name}): a passage like "{e.span}" → {e.answer}' for e in exemplars
    ]
    return (
        "EXAMPLES — illustrative passages from OTHER contracts (not the one below); use only to recognise "
        "what each field looks like:\n" + "\n".join(lines)
    )
