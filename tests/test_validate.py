"""Tests for Layer-3 grounding: the grounding score and the three validator modes."""

from __future__ import annotations

from docintel.eval.prediction import ContractPrediction, FieldPrediction
from docintel.validate import (
    GroundingMode,
    Validator,
    grounding_score,
    is_grounded,
    prepare_source,
)

_SOURCE = (
    "This Agreement shall automatically renew for successive one (1) year terms "
    "unless either party gives ninety (90) days written notice of termination. "
    "This Agreement is governed by the laws of the State of Delaware."
)


def _score(quote: str | None) -> float:
    norm, tokens = prepare_source(_SOURCE)
    return grounding_score(quote, norm, tokens)


class TestGroundingScore:
    def test_verbatim_quote_is_fully_grounded(self) -> None:
        assert _score("successive one (1) year terms") == 1.0

    def test_case_and_whitespace_insensitive(self) -> None:
        assert _score("GOVERNED by  the   laws of the state of DELAWARE") == 1.0

    def test_absent_quote_scores_zero(self) -> None:
        assert _score(None) == 0.0
        assert _score("") == 0.0

    def test_fabricated_quote_scores_low(self) -> None:
        # None of these distinctive words appear in the source.
        assert _score("arbitration in Singapore under ICC rules") < 0.5

    def test_mostly_present_quote_scores_high_but_not_one(self) -> None:
        # One invented word ("thirty") among grounded ones -> high recall, below 1.0.
        score = _score("ninety days written notice of thirty")
        assert 0.75 <= score < 1.0

    def test_is_grounded_threshold(self) -> None:
        assert is_grounded(1.0)
        assert is_grounded(0.75)
        assert not is_grounded(0.74)


def _prediction() -> ContractPrediction:
    return ContractPrediction(
        contract_id="c1",
        fields={
            "grounded_field": FieldPrediction(
                present=True, value="Delaware", evidence_quote="laws of the State of Delaware"
            ),
            "ungrounded_field": FieldPrediction(
                present=True, value="Singapore", evidence_quote="disputes resolved in Singapore"
            ),
            "absent_field": FieldPrediction(present=False, value=None, evidence_quote=None),
        },
    )


class TestValidatorModes:
    def test_off_is_a_noop(self) -> None:
        out = Validator(GroundingMode.OFF).apply(_prediction(), _SOURCE)
        assert out.prediction == _prediction()
        assert out.verdicts == ()

    def test_flag_reports_but_does_not_change_predictions(self) -> None:
        out = Validator(GroundingMode.FLAG).apply(_prediction(), _SOURCE)
        # Predictions untouched...
        assert out.prediction.fields["ungrounded_field"].present is True
        # ...but both present fields get a verdict, and the bad one is flagged ungrounded.
        by_key = {v.field_key: v for v in out.verdicts}
        assert by_key["grounded_field"].grounded is True
        assert by_key["ungrounded_field"].grounded is False
        assert by_key["ungrounded_field"].suppressed is False
        assert "absent_field" not in by_key  # absent fields aren't checked

    def test_enforce_suppresses_ungrounded_positive(self) -> None:
        out = Validator(GroundingMode.ENFORCE).apply(_prediction(), _SOURCE)
        fields = out.prediction.fields
        # Grounded assertion survives untouched.
        assert fields["grounded_field"].present is True
        assert fields["grounded_field"].value == "Delaware"
        # Ungrounded assertion is dropped to absent.
        assert fields["ungrounded_field"].present is False
        assert fields["ungrounded_field"].value is None
        assert fields["ungrounded_field"].evidence_quote is None
        # Already-absent field is left alone.
        assert fields["absent_field"].present is False


class TestValidationStats:
    def test_counts_roll_up(self) -> None:
        from docintel.validate import ValidationStats

        stats = ValidationStats(mode="enforce")
        out = Validator(GroundingMode.ENFORCE).apply(_prediction(), _SOURCE)
        for v in out.verdicts:
            stats.add(v)
        assert stats.n_present_checked == 2
        assert stats.n_ungrounded == 1
        assert stats.n_suppressed == 1
