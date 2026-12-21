"""Build the extraction prompt from the field registry — so the prompt can never list a field the
scorer doesn't know, or vice versa.

Design choices worth defending in an interview:
  - The contract *id / filename is never shown.* CUAD filenames often equal the contract title, which is
    itself a target field (``document_name``); leaking it would inflate that field's score.
  - Every field is described with its type and an explicit "absent" instruction, because the headline
    metric is hallucination behaviour on near-absent clauses, not just recall on common ones.
  - Evidence must be a verbatim quote: that's what makes the output auditable and what M4's validation
    layer will check against the source text.
"""

from __future__ import annotations

from docintel.schema.fields import TARGET_FIELDS, FieldSpec

_SYSTEM = """You are a meticulous contracts analyst. You extract structured facts from a single \
commercial contract and you NEVER invent information.

Rules:
- Decide, for every requested field, whether it is genuinely present in THIS contract.
- If a field is absent, set present=false and leave value and evidence_quote null. Do not guess.
- When present, set present=true and copy a short VERBATIM quote from the contract into evidence_quote \
(exact substring, not a paraphrase).
- For value: give the fact itself (a date, the party names, a duration, the governing jurisdiction). \
For yes/no clause-presence fields, value may be null — presence is the answer.
- Prefer precision over recall: an unsupported answer is worse than admitting the field is absent."""


def build_system_prompt() -> str:
    return _SYSTEM


def _field_guide(fields: tuple[FieldSpec, ...]) -> str:
    lines = []
    for f in fields:
        lines.append(f"- {f.key} ({f.field_type.value}) — {f.name}: {f.description}")
    return "\n".join(lines)


def build_user_prompt(contract_text: str, fields: tuple[FieldSpec, ...] = TARGET_FIELDS) -> str:
    """The user message: the field guide, then the full contract text."""
    return (
        "Extract the following fields from the contract below. "
        "Return one object per field key, each with present / value / evidence_quote / page.\n\n"
        "FIELDS:\n"
        f"{_field_guide(fields)}\n\n"
        "CONTRACT:\n"
        '"""\n'
        f"{contract_text}\n"
        '"""'
    )
