"""Per-type matcher tests, including the deliberate tolerances."""

from docintel.eval.matchers import evidence_overlap, values_match
from docintel.schema import FieldType


class TestValuesMatch:
    def test_date_equal_formats(self) -> None:
        assert values_match(FieldType.DATE, "5/8/14", "2014-05-08") is True

    def test_date_mismatch(self) -> None:
        assert values_match(FieldType.DATE, "5/8/14", "5/9/14") is False

    def test_duration_tolerance_absorbs_month_year_ambiguity(self) -> None:
        # 12 months (360d) vs 1 year (365d) should match within tolerance.
        assert values_match(FieldType.DURATION, "12 months", "1 year") is True

    def test_duration_genuinely_different(self) -> None:
        assert values_match(FieldType.DURATION, "1 year", "2 years") is False

    def test_categorical_normalized(self) -> None:
        assert values_match(FieldType.CATEGORICAL, "Delaware", "State of Delaware") is True
        assert values_match(FieldType.CATEGORICAL, "Delaware", "New York") is False

    def test_entity_jaccard(self) -> None:
        gold = 'Acme Inc. ("Acme"); Beta LLC ("Beta")'
        pred = "Acme Incorporated; Beta LLC"
        assert values_match(FieldType.ENTITY, gold, pred) is True

    def test_entity_disjoint(self) -> None:
        assert values_match(FieldType.ENTITY, "Acme Inc", "Zeta Corp") is False

    def test_clause_presence_always_true_when_both_present(self) -> None:
        # No value to compare; presence agreement is the scorer's job.
        assert values_match(FieldType.CLAUSE_PRESENCE, None, None) is True


class TestEvidenceOverlap:
    def test_identical(self) -> None:
        assert evidence_overlap("governed by Delaware law", ("governed by Delaware law",)) == 1.0

    def test_partial(self) -> None:
        score = evidence_overlap("Delaware law", ("governed by Delaware law",))
        assert 0.0 < score < 1.0

    def test_no_quote(self) -> None:
        assert evidence_overlap(None, ("something",)) == 0.0
        assert evidence_overlap("something", ()) == 0.0
