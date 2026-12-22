"""Date-scoring lens: relative dates on gold-absent contracts are forgiven; real errors are not."""

from __future__ import annotations

from docintel.eval.date_lens import DateRow, date_field_result, is_calendar_date


class TestIsCalendarDate:
    def test_calendar_forms(self) -> None:
        assert is_calendar_date("January 1, 1998")
        assert is_calendar_date("7/22/2019")

    def test_relative_and_empty_are_not(self) -> None:
        assert not is_calendar_date("upon execution")
        assert not is_calendar_date("the date of last signing")
        assert not is_calendar_date("")
        assert not is_calendar_date(None)


class TestDateFieldResult:
    def test_relative_on_absent_is_forgiven_not_penalized(self) -> None:
        # Gold absent, model gives a grounded relative date → strict flags a hallucination; forgiving doesn't.
        rows: list[DateRow] = [(False, None, True, "upon execution")]
        r = date_field_result(rows)
        assert r.relative_on_absent == 1
        assert r.strict.hallucination == 1.0
        assert r.forgiving.hallucination == 0.0
        assert r.strict.precision == 0.0  # 0 TP, 1 FP
        assert r.forgiving.precision == 1.0  # FP forgiven → nothing wrong predicted

    def test_calendar_date_on_absent_is_still_a_hallucination(self) -> None:
        # Gold absent, model invents a concrete calendar date → penalized in BOTH lenses.
        rows: list[DateRow] = [(False, None, True, "March 3, 2020")]
        r = date_field_result(rows)
        assert r.relative_on_absent == 0
        assert r.strict.hallucination == 1.0
        assert r.forgiving.hallucination == 1.0

    def test_gold_present_cases_are_identical_across_lenses(self) -> None:
        rows: list[DateRow] = [
            (True, "January 1, 1998", True, "1/1/1998"),  # TP
            (True, "January 1, 1998", True, "upon execution"),  # mismatch → FP+FN in both
            (True, "January 1, 1998", False, None),  # FN in both
        ]
        r = date_field_result(rows)
        assert r.strict.recall == r.forgiving.recall
        assert r.strict.f1 == r.forgiving.f1
        # one TP out of three golds, with one wrong-value and one miss
        assert r.strict.recall == 1 / 3

    def test_forgiving_beats_strict_only_via_precision(self) -> None:
        rows: list[DateRow] = [
            (True, "1/1/2020", True, "1/1/2020"),  # TP
            (False, None, True, "upon execution"),  # relative on absent
            (False, None, True, "the effective date"),  # relative on absent
        ]
        r = date_field_result(rows)
        assert r.strict.precision == 1 / 3  # 1 TP, 2 FP
        assert r.forgiving.precision == 1.0  # both relative FPs forgiven
        assert r.forgiving.f1 > r.strict.f1
