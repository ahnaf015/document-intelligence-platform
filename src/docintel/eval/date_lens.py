"""A second scoring lens for date fields, to separate real errors from a known CUAD gold artifact.

CUAD's date answer columns record only **concrete calendar dates**. But contracts routinely define a date
*relatively* — "upon execution", "the date of last signing" — and the model (correctly) extracts those. Under
the strict scorer, a relative date on a contract CUAD left blank counts as a hallucination (gold absent,
predicted present → FP), even though the model read the contract right. Error analysis (Journal Entry 8)
showed this inflates the apparent date-field error.

This lens reports date fields two ways, side by side, without touching the locked primary scorer (ADR-0003):

- **strict** — exactly the scorer's rule (calendar dates only).
- **relative-forgiving** — identical, except a *gold-absent* contract where the model predicted a value that
  does **not** parse as a calendar date is treated as out of CUAD's scope: neither credited nor penalized.
  (Gold-present cases stay strict — a relative answer where a calendar date exists is still a miss.)

The gap between the two is a measurement of how much of the date "error" is the gold artifact versus real.
"""

from __future__ import annotations

from dataclasses import dataclass

from docintel.eval import normalize as norm
from docintel.eval.matchers import values_match
from docintel.schema import FieldType


def is_calendar_date(value: str | None) -> bool:
    """True if ``value`` parses to a concrete calendar date (not a relative/defined reference, not empty)."""
    return value is not None and value.strip() != "" and norm.normalize_date(value) is not None


@dataclass(frozen=True, slots=True)
class LensMetrics:
    precision: float
    recall: float
    f1: float
    hallucination: float


@dataclass(frozen=True, slots=True)
class DateFieldResult:
    strict: LensMetrics
    forgiving: LensMetrics
    n: int
    gold_absent: int
    relative_on_absent: int  # gold-absent contracts where the model gave a grounded relative date


# One (contract, date-field) row: gold presence/value and the model's presence/value.
DateRow = tuple[bool, str | None, bool, str | None]


def _pr_f1(tp: int, fp: int, fn: int) -> LensMetrics:
    p = tp / (tp + fp) if (tp + fp) else 1.0
    r = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = 2 * p * r / (p + r) if (p + r) else 0.0
    return LensMetrics(p, r, f1, 0.0)


def date_field_result(rows: list[DateRow]) -> DateFieldResult:
    """Score one date field under both lenses from its (gold, pred) rows."""
    tp = fp_strict = fp_forgiving = fn = 0
    gold_absent = relative_on_absent = 0
    halluc_strict = halluc_forgiving = 0

    for gold_present, gold_value, pred_present, pred_value in rows:
        matched = (
            pred_present
            and gold_present
            and values_match(FieldType.DATE, gold_value, pred_value)
        )
        tp += int(matched)
        wrong = gold_present and pred_present and not matched
        fn += int((gold_present and not pred_present) or wrong)

        if not gold_present:
            gold_absent += 1
            if pred_present:
                is_relative = not is_calendar_date(pred_value)
                relative_on_absent += int(is_relative)
                fp_strict += 1
                halluc_strict += 1
                # Forgiving: a relative date on a gold-absent contract is out of CUAD's scope.
                if not is_relative:
                    fp_forgiving += 1
                    halluc_forgiving += 1
        elif wrong:  # gold present but value mismatched — a real error in both lenses
            fp_strict += 1
            fp_forgiving += 1

    strict = _pr_f1(tp, fp_strict, fn)
    forgiving = _pr_f1(tp, fp_forgiving, fn)
    return DateFieldResult(
        strict=LensMetrics(strict.precision, strict.recall, strict.f1, _rate(halluc_strict, gold_absent)),
        forgiving=LensMetrics(
            forgiving.precision, forgiving.recall, forgiving.f1, _rate(halluc_forgiving, gold_absent)
        ),
        n=len(rows),
        gold_absent=gold_absent,
        relative_on_absent=relative_on_absent,
    )


def _rate(n: int, denom: int) -> float:
    return n / denom if denom else 0.0
