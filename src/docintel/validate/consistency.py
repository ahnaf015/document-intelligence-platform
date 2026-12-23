"""Cross-field consistency checks: catch extractions that are internally impossible.

Grounding (Layer 3) asks "is this value in the contract?"; it can't ask "do these values make sense
*together*?" A contract that expires before it takes effect, or a renewal term of zero days, is wrong no
matter how well each field grounds. These are pure domain rules — no model call, no gold — so they run free
at inference time and give a precision signal grounding can't: a violation means at least one field is wrong.

We keep the rules **conservative** — only unambiguous impossibilities — so a violation is a real signal, not
a style quibble. (We deliberately do not assert agreement-date ≤ effective-date: contracts are routinely
"effective as of" a date before or after signing.)
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from docintel.eval import normalize as norm

_MAX_PLAUSIBLE_DAYS = 100 * 365  # a 100-year term is the outer edge of plausible; beyond it is a parse error


@dataclass(frozen=True, slots=True)
class Violation:
    """One broken cross-field rule and the fields implicated in it."""

    rule: str
    fields: tuple[str, ...]
    detail: str


def _calendar(value: str | None) -> str | None:
    """ISO date if ``value`` is a concrete calendar date, else None (drops PERPETUAL and relative dates)."""
    iso = norm.normalize_date(value)
    return iso if iso is not None and iso != norm.PERPETUAL else None


def check_consistency(values: Mapping[str, str | None]) -> list[Violation]:
    """Return the consistency violations in one contract's extracted values (keyed by field key)."""
    violations: list[Violation] = []

    effective = _calendar(values.get("effective_date"))
    expiration = _calendar(values.get("expiration_date"))
    if effective and expiration and expiration < effective:
        violations.append(
            Violation(
                rule="expiration_before_effective",
                fields=("effective_date", "expiration_date"),
                detail=f"expiration {expiration} precedes effective {effective}",
            )
        )

    for key in ("renewal_term", "notice_to_terminate_renewal"):
        days = norm.normalize_duration(values.get(key))
        if isinstance(days, int) and (days <= 0 or days > _MAX_PLAUSIBLE_DAYS):
            violations.append(
                Violation(rule="implausible_duration", fields=(key,), detail=f"{days} days")
            )

    return violations
