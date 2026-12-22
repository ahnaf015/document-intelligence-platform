"""Validation: the layers that turn raw extraction into *trustworthy* extraction.

Each layer is gold-free and runs at inference time (it never sees the answer key), so everything here
also works on a brand-new contract in production — not just on the eval split.

- **Layer 2 (semantics)** lives in ``eval.normalize`` — one normalizer per type, shared with the matcher.
- **Layer 3 (grounding)** is here: does the model's cited quote actually appear in the source contract?
"""

from docintel.validate.consistency import Violation, check_consistency
from docintel.validate.grounding import GROUNDING_MIN, grounding_score, is_grounded, prepare_source
from docintel.validate.repair import Repairer, RepairOutcome, RepairStats
from docintel.validate.validator import (
    FieldVerdict,
    GroundingMode,
    ValidationStats,
    Validator,
)

__all__ = [
    "GROUNDING_MIN",
    "FieldVerdict",
    "GroundingMode",
    "RepairOutcome",
    "RepairStats",
    "Repairer",
    "ValidationStats",
    "Validator",
    "Violation",
    "check_consistency",
    "grounding_score",
    "is_grounded",
    "prepare_source",
]
