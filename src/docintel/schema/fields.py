"""The target-field registry: the single source of truth for what we extract and how we score it.

Each `FieldSpec` ties one extraction field to:
  - the CUAD category it comes from (the column names in master_clauses.csv),
  - the *type* of value it holds (which decides the matching rule used by the scorer in M2),
  - a human description (reused as guidance in the extraction prompt in M3),
  - a difficulty label and the corpus positive rate (from the M1 EDA) for analysis.

16 fields were chosen (see docs/decisions/ADR-0002) to cover all five field types with an easy *and* a
hard case where possible, and to span the full frequency range (100% down to 3%) so precision and
hallucination behaviour are measurable on both common and near-absent clauses.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class FieldType(StrEnum):
    """The five value shapes we report on. Each maps to a distinct matching rule in the scorer."""

    ENTITY = "entity"  # names of organisations/people; set/fuzzy match
    DATE = "date"  # a calendar date; parse both sides then compare
    DURATION = "duration"  # a length of time; normalise to days then compare
    CATEGORICAL = "categorical"  # a value from a bounded vocabulary (e.g. jurisdiction); normalised exact
    CLAUSE_PRESENCE = "clause_presence"  # does the clause exist? yes/no + supporting quote


class Difficulty(StrEnum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


@dataclass(frozen=True, slots=True)
class FieldSpec:
    """One field we extract from a contract."""

    key: str  # stable snake_case id used in code, JSON, and the DB
    name: str  # display name
    field_type: FieldType
    cuad_category: str  # the clause-column name in master_clauses.csv
    description: str  # what to extract; reused in the extraction prompt
    difficulty: Difficulty
    positive_rate: float  # fraction of the 510-contract corpus containing it (from EDA)
    answer_column: str | None = None  # override when the '-Answer' column name is irregular

    @property
    def cuad_answer_column(self) -> str:
        """Column in master_clauses.csv holding the normalised gold answer."""
        return self.answer_column or f"{self.cuad_category}-Answer"


# fmt: off
TARGET_FIELDS: tuple[FieldSpec, ...] = (
    # --- entity ---
    FieldSpec("parties", "Parties", FieldType.ENTITY, "Parties",
              "The two or more parties (organisations or individuals) who signed the contract.",
              Difficulty.EASY, 1.00),
    FieldSpec("document_name", "Document Name", FieldType.ENTITY, "Document Name",
              "The title/name of the contract (e.g. 'Supply Agreement'). Baseline sanity field.",
              Difficulty.EASY, 1.00),

    # --- date ---
    FieldSpec("agreement_date", "Agreement Date", FieldType.DATE, "Agreement Date",
              "The date the contract was signed/entered into, as mm/dd/yyyy.",
              Difficulty.EASY, 0.92),
    FieldSpec("effective_date", "Effective Date", FieldType.DATE, "Effective Date",
              "The date the contract becomes effective; may be relative (e.g. 'upon execution').",
              Difficulty.HARD, 0.76),
    FieldSpec("expiration_date", "Expiration Date", FieldType.DATE, "Expiration Date",
              "The date the initial term expires; may be computed from a term, or 'Perpetual'.",
              Difficulty.HARD, 0.81),

    # --- duration ---
    FieldSpec("renewal_term", "Renewal Term", FieldType.DURATION, "Renewal Term",
              "The renewal term after the initial term expires (e.g. 'successive 1 year periods').",
              Difficulty.MEDIUM, 0.35),
    FieldSpec("notice_to_terminate_renewal", "Notice Period to Terminate Renewal", FieldType.DURATION,
              "Notice Period To Terminate Renewal",
              "The notice period required to terminate renewal (e.g. '60 days').",
              Difficulty.HARD, 0.22, answer_column="Notice Period To Terminate Renewal- Answer"),

    # --- categorical ---
    FieldSpec("governing_law", "Governing Law", FieldType.CATEGORICAL, "Governing Law",
              "Which state's/country's law governs the contract (a US state, non-US province, or country).",
              Difficulty.MEDIUM, 0.86),

    # --- clause presence ---
    FieldSpec("anti_assignment", "Anti-Assignment", FieldType.CLAUSE_PRESENCE, "Anti-Assignment",
              "Is consent or notice required if the contract is assigned to a third party?",
              Difficulty.MEDIUM, 0.73),
    FieldSpec("cap_on_liability", "Cap on Liability", FieldType.CLAUSE_PRESENCE, "Cap On Liability",
              "Is there a cap on one party's liability under the contract?",
              Difficulty.MEDIUM, 0.54),
    FieldSpec("uncapped_liability", "Uncapped Liability", FieldType.CLAUSE_PRESENCE, "Uncapped Liability",
              "Is a party's liability uncapped/unlimited for certain breaches? (Opposite of the cap clause.)",
              Difficulty.HARD, 0.22),
    FieldSpec("audit_rights", "Audit Rights", FieldType.CLAUSE_PRESENCE, "Audit Rights",
              "Does one party have the right to audit the books/records/premises of the counterparty?",
              Difficulty.MEDIUM, 0.42),
    FieldSpec("change_of_control", "Change of Control", FieldType.CLAUSE_PRESENCE, "Change Of Control",
              "Does a change of control (merger/stock sale) trigger a right, consent, or notice requirement?",
              Difficulty.HARD, 0.24),
    FieldSpec("non_compete", "Non-Compete", FieldType.CLAUSE_PRESENCE, "Non-Compete",
              "Is there a restriction on a party's ability to compete, or to operate in a geography/sector?",
              Difficulty.HARD, 0.23),
    # CUAD labels only the *presence* of a warranty-duration clause (Yes/No), not the duration value,
    # so this is a clause-presence field, not a duration one (the data corrected an initial assumption).
    FieldSpec("warranty_duration", "Warranty Duration", FieldType.CLAUSE_PRESENCE, "Warranty Duration",
              "Is there a clause stating the duration of a warranty against defects/errors?",
              Difficulty.MEDIUM, 0.15),
    FieldSpec("source_code_escrow", "Source Code Escrow", FieldType.CLAUSE_PRESENCE, "Source Code Escrow",
              "Is one party required to deposit source code into escrow? (Rare: hallucination-stress field.)",
              Difficulty.HARD, 0.03),
)
# fmt: on


_BY_KEY: dict[str, FieldSpec] = {f.key: f for f in TARGET_FIELDS}


def get_field(key: str) -> FieldSpec:
    """Look up a field by its stable key, or raise KeyError."""
    return _BY_KEY[key]


def fields_by_type(field_type: FieldType) -> list[FieldSpec]:
    """All target fields of a given type, in registry order."""
    return [f for f in TARGET_FIELDS if f.field_type is field_type]
