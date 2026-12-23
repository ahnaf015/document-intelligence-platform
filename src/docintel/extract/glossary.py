"""Domain-vocabulary context engineering: a contract-vocabulary note per field.

The video brief calls this out explicitly: *"a lot of documents carry their own vocabulary ... you'll
need good context engineering skills to make sure all those terms are understood during extraction."*

The field *description* in the registry answers "what is this field?" in one line. This glossary answers a
different question the description cannot: **"what does this clause actually look like in the wild, and how
do I tell it apart from its neighbours?"** — the synonyms it hides behind and the disambiguation rules that
trip models up (notice-to-terminate-renewal vs. a general termination notice; uncapped-liability carve-outs
vs. a second cap; governing *law* vs. venue/forum).

It is wired as a clean on/off block (``--glossary``) so its effect is a measurable ablation, not an
unfalsifiable "we improved the prompt". Expected senior finding: the lift is larger on weaker models, whose
priors need the vocabulary more; a frontier model may already know most of it.

Notes are grounded in CUAD's clause-category definitions, condensed to the phrasings that matter.
"""

from __future__ import annotations

from docintel.schema.fields import TARGET_FIELDS, FieldSpec

# One note per field key. Each: the phrasings the clause hides behind + the disambiguation rule.
# Keep them tight — this is a prompt cost paid on every call.
_NOTES: dict[str, str] = {
    "parties": (
        "The signing legal entities, named in the preamble ('by and between X ... and Y') or signature "
        "block. Extract the full legal names, not their defined short names ('Company', 'Licensee')."
    ),
    "document_name": (
        "The contract's own title — at the top of the document or named in the preamble ('this Supply "
        "Agreement'). Never the file name."
    ),
    "agreement_date": (
        "The execution date in the preamble/signature block: 'dated as of', 'entered into on', "
        "'made this __ day of __'. The date it was signed, which may differ from when it takes effect."
    ),
    "effective_date": (
        "When the contract becomes effective: 'shall become effective', 'Effective Date means'. Frequently "
        "RELATIVE rather than a calendar date ('upon execution', 'the date of last signature', 'the "
        "Closing Date') — extract the relative phrase verbatim when no calendar date is given."
    ),
    "expiration_date": (
        "When the initial term ends: 'shall expire on', 'remain in effect until', or computed from the term "
        "('for three (3) years from the Effective Date'). May be 'Perpetual' / 'in perpetuity'. This is the "
        "end of the INITIAL term, not of a renewal."
    ),
    "renewal_term": (
        "The length of each renewal period AFTER the initial term: 'automatically renew for successive "
        "periods of', 'evergreen', 'renewal term of'. Extract the period length — NOT the notice needed to "
        "stop renewal (that is a separate field)."
    ),
    "notice_to_terminate_renewal": (
        "The advance notice required to STOP an automatic renewal: 'unless either party gives X days notice "
        "prior to the end of the then-current term'. Distinct from a general right-to-terminate notice — it "
        "is tied specifically to preventing auto-renewal."
    ),
    "governing_law": (
        "The law that governs the contract: 'governed by and construed in accordance with the laws of X'. "
        "Extract the jurisdiction (a US state, province, or country). Do NOT report venue/forum ('courts "
        "located in') unless that is the only jurisdiction stated."
    ),
    "anti_assignment": (
        "Consent or notice required to assign the contract to a third party: 'may not assign without the "
        "prior written consent of', 'neither party may assign'. Presence of a restriction on assignment."
    ),
    "cap_on_liability": (
        "A ceiling on damages: 'in no event shall ... exceed', 'aggregate liability shall not exceed', "
        "'maximum / total liability', 'limitation of liability'. The clause that caps how much one party "
        "can owe."
    ),
    "uncapped_liability": (
        "Carve-outs where liability is NOT limited — the opposite of a cap: 'nothing shall limit liability "
        "for', 'the cap shall not apply to' (gross negligence, willful misconduct, indemnification, IP "
        "infringement, breach of confidentiality). Not a second cap; an exception to one."
    ),
    "audit_rights": (
        "A right to inspect the counterparty's books, records, or premises: 'right to audit', 'inspect and "
        "examine the books and records', 'upon reasonable notice ... audit'."
    ),
    "change_of_control": (
        "A merger, consolidation, or sale of control that triggers a right, consent, or notice: 'change of "
        "control', 'merger, consolidation or sale of all or substantially all assets', 'acquired by'."
    ),
    "non_compete": (
        "A restriction on competing or an exclusivity obligation: 'shall not compete', 'non-competition', "
        "'exclusive', restriction on operating in a named geography, market, or with competitors. "
        "Exclusivity counts."
    ),
    "warranty_duration": (
        "A time-bounded warranty against defects/errors: 'warrants ... for a period of', 'warranty period "
        "of ninety (90) days'. Presence of a DURATIONAL warranty — not the duration value itself."
    ),
    "source_code_escrow": (
        "An obligation to deposit source code with an escrow agent: 'source code ... escrow', 'deposit the "
        "source code into escrow', 'escrow agreement'. Rare — mark present only on an explicit source-code "
        "escrow, not any escrow."
    ),
}


def glossary_note(key: str) -> str | None:
    """The contract-vocabulary note for a field key, or None if it has no note."""
    return _NOTES.get(key)


def build_glossary_block(fields: tuple[FieldSpec, ...] = TARGET_FIELDS) -> str:
    """Render the glossary as a labelled prompt block for the given fields (on/off ablatable)."""
    lines = [
        "CONTRACT VOCABULARY — how each clause is typically phrased, and how to tell it apart from its "
        "neighbours. Use this to recognise a clause even when it carries no matching heading:",
    ]
    for f in fields:
        note = _NOTES.get(f.key)
        if note:
            lines.append(f"- {f.key} — {note}")
    return "\n".join(lines)
