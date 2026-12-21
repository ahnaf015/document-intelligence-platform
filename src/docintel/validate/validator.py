"""Apply the grounding layer to a contract's predictions.

Three modes, so the effect can be measured as an ablation rather than asserted:

- ``off``     — do nothing (the baseline).
- ``flag``    — compute grounding and report it, but leave predictions untouched (pure observability;
                scores are identical to ``off``).
- ``enforce`` — when the model says a field is *present* but its quote is not grounded, drop the
                assertion (present -> absent). This is the precision lever: it converts an ungrounded,
                likely-wrong positive into a non-assertion, trading some recall for precision.

The validator is gold-free: it only ever looks at the prediction and the contract text.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from docintel.eval.prediction import ContractPrediction, FieldPrediction
from docintel.validate.grounding import GROUNDING_MIN, grounding_score, prepare_source


class GroundingMode(StrEnum):
    OFF = "off"
    FLAG = "flag"
    ENFORCE = "enforce"
    REPAIR = "repair"  # Layer 4: re-ask ungrounded fields instead of dropping them (handled by the Extractor)


@dataclass(frozen=True, slots=True)
class FieldVerdict:
    """What grounding decided for one present field."""

    contract_id: str
    field_key: str
    score: float
    grounded: bool
    suppressed: bool


@dataclass(slots=True)
class ValidationStats:
    """Roll-up of what the validator did across a run."""

    mode: str = GroundingMode.OFF.value
    n_present_checked: int = 0
    n_ungrounded: int = 0
    n_suppressed: int = 0

    def add(self, verdict: FieldVerdict) -> None:
        self.n_present_checked += 1
        if not verdict.grounded:
            self.n_ungrounded += 1
        if verdict.suppressed:
            self.n_suppressed += 1


@dataclass(frozen=True, slots=True)
class ValidationOutcome:
    """A validated prediction plus the per-field grounding verdicts behind it."""

    prediction: ContractPrediction
    verdicts: tuple[FieldVerdict, ...] = ()


class Validator:
    """Applies grounding to one contract's predictions, per the configured mode."""

    def __init__(self, mode: GroundingMode = GroundingMode.OFF, minimum: float = GROUNDING_MIN):
        self._mode = mode
        self._min = minimum

    @property
    def mode(self) -> GroundingMode:
        return self._mode

    @property
    def active(self) -> bool:
        return self._mode is not GroundingMode.OFF

    def apply(self, prediction: ContractPrediction, contract_text: str) -> ValidationOutcome:
        if not self.active:
            return ValidationOutcome(prediction=prediction)

        source_norm, source_tokens = prepare_source(contract_text)
        new_fields: dict[str, FieldPrediction] = {}
        verdicts: list[FieldVerdict] = []

        for key, fp in prediction.fields.items():
            if not fp.present:
                new_fields[key] = fp
                continue
            score = grounding_score(fp.evidence_quote, source_norm, source_tokens)
            grounded = score >= self._min
            suppress = self._mode is GroundingMode.ENFORCE and not grounded
            verdicts.append(
                FieldVerdict(
                    contract_id=prediction.contract_id,
                    field_key=key,
                    score=score,
                    grounded=grounded,
                    suppressed=suppress,
                )
            )
            new_fields[key] = (
                FieldPrediction(present=False, value=None, evidence_quote=None) if suppress else fp
            )

        return ValidationOutcome(
            prediction=ContractPrediction(contract_id=prediction.contract_id, fields=new_fields),
            verdicts=tuple(verdicts),
        )
