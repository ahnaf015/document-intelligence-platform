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

from dataclasses import dataclass
from enum import StrEnum

from docintel.schema.fields import TARGET_FIELDS, FieldSpec


class PromptVariant(StrEnum):
    """Which system-prompt policy to use for the precision/recall trade (ablated in Journal Entry 16)."""

    PRECISION = "precision"  # one uniform precision bias (original)
    BALANCED = "balanced"  # field-type-aware: strict on values, thorough on clause presence


# Shared head: the rules that don't depend on the precision/recall policy.
_HEAD = """You are a meticulous contracts analyst. You extract structured facts from a single \
commercial contract and you NEVER invent information.

Rules:
- Decide, for every requested field, whether it is genuinely present in THIS contract.
- If a field is absent, set present=false and leave value and evidence_quote null. Do not guess.
- When present, set present=true and copy a short VERBATIM quote from the contract into evidence_quote \
(exact substring, not a paraphrase).
- For value: give the fact itself (a date, the party names, a duration, the governing jurisdiction). \
For yes/no clause-presence fields, value may be null — presence is the answer.
- For every field, also give `confidence`: your calibrated probability (0.0–1.0) that the answer is correct. \
Use the full range — reserve high confidence for clear-cut cases and lower it when the text is ambiguous."""

# Original policy: one precision bias for every field.
_PRECISION_TAIL = """
- Prefer precision over recall: an unsupported answer is worse than admitting the field is absent."""

# Field-type-aware policy: keep the precision bias on *values*, but ask for thoroughness on *clause presence*,
# where the real loss was recall (the clause is there, phrased indirectly, and the model stayed silent).
_BALANCED_TAIL = """
- For VALUE fields (entity, date, duration, categorical): prefer precision — extract a value only when it is \
clearly stated, and never guess. An unsupported value is worse than admitting absence.
- For CLAUSE-PRESENCE (yes/no) fields: be thorough — these clauses are often embedded in dense sections and \
rarely carry a matching heading. Mark present whenever the contract substantively addresses the matter (and \
cite the governing text); mark absent only when the contract is genuinely silent. For these fields, \
missing a clause that is present is the costly error."""

_SYSTEM = _HEAD + _PRECISION_TAIL  # unchanged from the original, byte-for-byte


def build_system_prompt(variant: PromptVariant = PromptVariant.PRECISION) -> str:
    return _HEAD + (_BALANCED_TAIL if variant is PromptVariant.BALANCED else _PRECISION_TAIL)


def _field_guide(fields: tuple[FieldSpec, ...]) -> str:
    lines = []
    for f in fields:
        lines.append(f"- {f.key} ({f.field_type.value}) — {f.name}: {f.description}")
    return "\n".join(lines)


def build_user_prompt(
    contract_text: str,
    fields: tuple[FieldSpec, ...] = TARGET_FIELDS,
    examples: str = "",
    glossary: str = "",
) -> str:
    """The user message: field guide, optional glossary + few-shot examples, then the contract text.

    ``glossary`` is the optional contract-vocabulary block (see ``extract.glossary``) — on/off ablatable
    domain context engineering. It sits right after the field guide so the model reads the vocabulary
    before it sees any exemplars or the contract itself.
    """
    glossary_section = f"{glossary}\n\n" if glossary else ""
    examples_section = f"{examples}\n\n" if examples else ""
    return (
        "Extract the following fields from the contract below. "
        "Return one object per field key, each with present / value / evidence_quote / page.\n\n"
        "FIELDS:\n"
        f"{_field_guide(fields)}\n\n"
        f"{glossary_section}"
        f"{examples_section}"
        "CONTRACT:\n"
        '"""\n'
        f"{contract_text}\n"
        '"""'
    )


# A header the repair prompt always carries, so a test responder (or a log reader) can tell a repair
# call apart from a first-pass extraction.
REPAIR_MARKER = "RE-EXAMINE (grounding check failed)"


@dataclass(frozen=True, slots=True)
class RepairTarget:
    """One field whose first-pass citation could not be found in the contract."""

    spec: FieldSpec
    prev_value: str | None
    prev_quote: str | None


def build_repair_prompt(contract_text: str, targets: tuple[RepairTarget, ...]) -> str:
    """Layer-4 repair message: re-ask ONLY the ungrounded fields, with the reason each was rejected."""
    blocks = []
    for t in targets:
        blocks.append(
            f"- {t.spec.key} ({t.spec.field_type.value}) — {t.spec.name}: {t.spec.description}\n"
            f"    You previously answered present with value={t.prev_value!r}, citing: {t.prev_quote!r}\n"
            f"    That quote was NOT found in the contract."
        )
    return (
        f"{REPAIR_MARKER}\n\n"
        "For each field below, your cited evidence quote could not be located in the contract text. "
        "Re-examine the contract and, for EACH field, do exactly one of:\n"
        "  (a) set present=true with a corrected evidence_quote copied EXACTLY (verbatim substring) "
        "from the contract, or\n"
        "  (b) set present=false if you cannot find supporting text. Do not guess.\n\n"
        "FIELDS TO RE-EXAMINE:\n"
        f"{chr(10).join(blocks)}\n\n"
        "CONTRACT:\n"
        '"""\n'
        f"{contract_text}\n"
        '"""'
    )
