"""Tests for cross-field consistency checks."""

from __future__ import annotations

from docintel.validate.consistency import check_consistency


def test_clean_extraction_has_no_violations() -> None:
    values = {
        "effective_date": "January 1, 2020",
        "expiration_date": "January 1, 2023",
        "renewal_term": "successive 1 year",
    }
    assert check_consistency(values) == []


def test_expiration_before_effective_is_flagged() -> None:
    v = check_consistency({"effective_date": "1/1/2023", "expiration_date": "1/1/2020"})
    assert len(v) == 1
    assert v[0].rule == "expiration_before_effective"
    assert set(v[0].fields) == {"effective_date", "expiration_date"}


def test_relative_or_missing_dates_are_not_compared() -> None:
    # "upon execution" isn't a calendar date → no false violation.
    assert check_consistency({"effective_date": "upon execution", "expiration_date": "1/1/2000"}) == []
    assert check_consistency({"expiration_date": "1/1/2000"}) == []


def test_implausible_duration_is_flagged() -> None:
    assert check_consistency({"renewal_term": "0 days"})[0].rule == "implausible_duration"
    assert check_consistency({"renewal_term": "500 years"})[0].rule == "implausible_duration"


def test_plausible_duration_passes() -> None:
    assert check_consistency({"renewal_term": "successive 2 years"}) == []
    assert check_consistency({"notice_to_terminate_renewal": "90 days"}) == []
