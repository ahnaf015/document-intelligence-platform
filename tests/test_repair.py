"""Tests for Layer-4 repair: the targeted re-ask and its three resolutions, on the mock provider."""

from __future__ import annotations

from typing import Any

from docintel.eval.prediction import ContractPrediction, FieldPrediction
from docintel.extract.extractor import Extractor
from docintel.extract.prompt import REPAIR_MARKER
from docintel.llm.mock import MockProvider
from docintel.validate import GroundingMode, Repairer, Validator

_SOURCE = "This Agreement is governed by the laws of the State of Delaware. It has no audit rights clause."


def _ungrounded_prediction() -> ContractPrediction:
    # The model claimed California, citing text that is not in the Delaware contract.
    return ContractPrediction(
        contract_id="c1",
        fields={
            "governing_law": FieldPrediction(
                present=True, value="California", evidence_quote="governed by the laws of California"
            )
        },
    )


def _repairer(repair_answer: dict[str, Any]) -> Repairer:
    def responder(system: str, user: str) -> dict[str, Any]:  # noqa: ARG001
        assert REPAIR_MARKER in user  # repair must use the repair prompt
        return repair_answer

    return Repairer(MockProvider(responder=responder))


class TestRepairResolutions:
    def test_flips_to_absent_when_model_backs_off(self) -> None:
        out = _repairer({"governing_law": {"present": False}}).repair(
            "c1", _SOURCE, _ungrounded_prediction(), ("governing_law",)
        )
        fp = out.prediction.fields["governing_law"]
        assert fp.present is False and fp.value is None
        assert out.stats.n_flipped_absent == 1
        assert out.stats.n_recovered == 0 and out.stats.n_low_confidence == 0
        assert out.stats.n_repair_calls == 1

    def test_recovers_when_new_quote_grounds(self) -> None:
        out = _repairer(
            {
                "governing_law": {
                    "present": True,
                    "value": "Delaware",
                    "evidence_quote": "governed by the laws of the State of Delaware",
                }
            }
        ).repair("c1", _SOURCE, _ungrounded_prediction(), ("governing_law",))
        fp = out.prediction.fields["governing_law"]
        assert fp.present is True and fp.value == "Delaware"
        assert fp.low_confidence is False
        assert out.stats.n_recovered == 1

    def test_keeps_but_flags_when_still_ungrounded(self) -> None:
        out = _repairer(
            {
                "governing_law": {
                    "present": True,
                    "value": "California",
                    "evidence_quote": "the laws of California apply",
                }
            }
        ).repair("c1", _SOURCE, _ungrounded_prediction(), ("governing_law",))
        fp = out.prediction.fields["governing_law"]
        assert fp.present is True  # not dropped — recall preserved
        assert fp.low_confidence is True  # but surfaced for review
        assert out.stats.n_low_confidence == 1

    def test_no_targets_makes_no_call(self) -> None:
        out = _repairer({}).repair("c1", _SOURCE, _ungrounded_prediction(), ())
        assert out.result is None
        assert out.stats.n_repair_calls == 0


class TestExtractorRepairIntegration:
    def test_extractor_repairs_ungrounded_field_end_to_end(self) -> None:
        def responder(system: str, user: str) -> dict[str, Any]:  # noqa: ARG001
            if REPAIR_MARKER in user:
                return {"governing_law": {"present": False}}  # repair: back off
            # First pass: assert an ungrounded Governing Law (everything else defaults absent).
            return {
                "governing_law": {
                    "present": True,
                    "value": "California",
                    "evidence_quote": "laws of California",
                }
            }

        provider = MockProvider(responder=responder)
        extractor = Extractor(
            provider,
            validator=Validator(GroundingMode.REPAIR),
            repairer=Repairer(provider),
        )
        outcome = extractor.extract("c1", _SOURCE)

        assert outcome.repair_result is not None  # a repair call happened
        assert outcome.repair_stats.n_targeted == 1
        assert outcome.repair_stats.n_flipped_absent == 1
        assert outcome.prediction.fields["governing_law"].present is False
