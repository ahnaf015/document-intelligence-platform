"""Normalizer tests — the parsing rules the scorer depends on."""

from docintel.eval.normalize import (
    PERPETUAL,
    normalize_date,
    normalize_duration,
    normalize_entity_names,
    normalize_jurisdiction,
)


class TestNormalizeDate:
    def test_two_digit_year_1900s(self) -> None:
        assert normalize_date("10/1/99") == "1999-10-01"

    def test_two_digit_year_2000s(self) -> None:
        assert normalize_date("5/8/14") == "2014-05-08"
        assert normalize_date("5/22/00") == "2000-05-22"

    def test_four_digit_year(self) -> None:
        assert normalize_date("11/15/2012") == "2012-11-15"

    def test_day_first_when_first_cannot_be_month(self) -> None:
        # 31 can't be a month, so this is DD/MM/YYYY.
        assert normalize_date("31/01/2025") == "2025-01-31"

    def test_partial_gold_date_is_none(self) -> None:
        # CUAD annotators use [] for unknown components; these can't be a full date.
        assert normalize_date("[]/[]/2019") is None
        assert normalize_date("04/[]/2005") is None

    def test_iso_passthrough(self) -> None:
        assert normalize_date("2014-05-08") == "2014-05-08"

    def test_month_name(self) -> None:
        assert normalize_date("May 8, 2014") == "2014-05-08"

    def test_perpetual(self) -> None:
        assert normalize_date("perpetual") == PERPETUAL
        assert normalize_date("Perpetual") == PERPETUAL

    def test_garbage_is_none(self) -> None:
        assert normalize_date("[]/[]/[]") is None
        assert normalize_date("") is None
        assert normalize_date(None) is None

    def test_invalid_calendar_date_is_none(self) -> None:
        assert normalize_date("13/40/2020") is None


class TestNormalizeDuration:
    def test_days(self) -> None:
        assert normalize_duration("60 days") == 60

    def test_months_to_days(self) -> None:
        assert normalize_duration("12 months") == 360

    def test_years_to_days(self) -> None:
        assert normalize_duration("2 years") == 730

    def test_ignores_successive_prefix(self) -> None:
        assert normalize_duration("successive 1 year") == 365
        assert normalize_duration("Successive 1 year") == 365

    def test_spelled_out_numbers(self) -> None:
        # Models write terms in prose; "two-year" must read the same as "2 years".
        assert normalize_duration("successive two-year terms") == 730
        assert normalize_duration("three (3) years") == 1095
        assert normalize_duration("ninety (90) days") == 90

    def test_number_glued_to_unit_by_punctuation(self) -> None:
        # Real failures from the dev run: a digit separated from its unit by ")" or "-".
        assert normalize_duration("successive terms of one (1) year each") == 365
        assert normalize_duration("successive 5-year terms") == 1825
        assert normalize_duration("successive 12-month periods") == 360

    def test_digit_echo_agrees_with_word(self) -> None:
        # "one (1) year" carries both a word and its numeral; result is unambiguous.
        assert normalize_duration("successive periods of one (1) year") == 365

    def test_perpetual(self) -> None:
        assert normalize_duration("perpetual") == PERPETUAL

    def test_non_duration_is_none(self) -> None:
        assert normalize_duration("7/22/2019; 7/22/2022") is None
        assert normalize_duration("") is None
        assert normalize_duration("subject to satisfactory performance") is None


class TestNormalizeJurisdiction:
    def test_plain_state(self) -> None:
        assert normalize_jurisdiction("New York") == "new york"

    def test_strips_state_of(self) -> None:
        assert normalize_jurisdiction("State of Delaware") == "delaware"

    def test_strips_usa_suffix(self) -> None:
        assert normalize_jurisdiction("California, USA") == "california"

    def test_abbreviation_expands(self) -> None:
        assert normalize_jurisdiction("NY") == "new york"

    def test_country(self) -> None:
        assert normalize_jurisdiction("People's Republic of China") == "people s republic of china"


class TestNormalizeEntityNames:
    def test_splits_and_strips_aliases_and_suffixes(self) -> None:
        raw = 'Birch First Global Investments Inc. ("Company"); Mount Knowledge Holdings Inc. ("MA")'
        names = normalize_entity_names(raw)
        assert "birch first global investments" in names
        assert "mount knowledge holdings" in names
        assert len(names) == 2

    def test_empty(self) -> None:
        assert normalize_entity_names("") == frozenset()
        assert normalize_entity_names(None) == frozenset()
