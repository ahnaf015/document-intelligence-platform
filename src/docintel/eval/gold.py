"""Build the gold set from CUAD: one typed GoldField per (contract, field).

Two cases:
  - clause-presence fields: presence comes from the clause column (non-empty list of spans);
  - value fields (entity/date/duration/categorical): presence means the '-Answer' column has a value,
    which becomes the gold value to match; the clause column supplies the evidence spans.
"""

from __future__ import annotations

import ast

from docintel.data import ContractRecord, clause_is_present, load_contract_index
from docintel.eval.prediction import GoldField, GoldSet
from docintel.schema import TARGET_FIELDS, FieldSpec, FieldType

# Obvious non-answers CUAD leaves in value columns.
_GARBAGE_ANSWERS = {"[]", "[]/[]/[]", "[]/[]/[] to present", "n/a"}


def _parse_spans(clause_cell: str) -> tuple[str, ...]:
    """Parse CUAD's stringified list of clause spans into a tuple of strings."""
    cell = clause_cell.strip()
    if not cell or cell == "[]":
        return ()
    try:
        parsed = ast.literal_eval(cell)
    except (ValueError, SyntaxError):
        return (cell,)
    if isinstance(parsed, list):
        return tuple(str(x).strip() for x in parsed if str(x).strip())
    return (str(parsed).strip(),)


def gold_field(field: FieldSpec, row: dict[str, str]) -> GoldField:
    clause_cell = row.get(field.cuad_category, "")
    spans = _parse_spans(clause_cell)
    if field.field_type is FieldType.CLAUSE_PRESENCE:
        return GoldField(present=clause_is_present(clause_cell), raw_value=None, evidence_spans=spans)
    answer = row.get(field.cuad_answer_column, "").strip()
    present = bool(answer) and answer.lower() not in _GARBAGE_ANSWERS
    return GoldField(present=present, raw_value=answer if present else None, evidence_spans=spans)


def build_gold_set(
    records: list[ContractRecord] | None = None,
    fields: tuple[FieldSpec, ...] = TARGET_FIELDS,
) -> GoldSet:
    """Build {contract_id: {field_key: GoldField}} for the given contracts (default: all of CUAD)."""
    recs = records if records is not None else load_contract_index()
    return {r.contract_id: {f.key: gold_field(f, r.row) for f in fields} for r in recs}
