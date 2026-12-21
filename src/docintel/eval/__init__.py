"""Evaluation: the ruler. Gold records, normalizers, per-type matchers, and the scorer.

Built and unit-tested *before* any LLM call, so when extraction numbers move later we trust the measurement.
"""

from docintel.eval.gold import build_gold_set
from docintel.eval.prediction import (
    ContractPrediction,
    FieldPrediction,
    GoldField,
    oracle_predictions,
)
from docintel.eval.scorer import FieldScore, ScoreReport, score

__all__ = [
    "ContractPrediction",
    "FieldPrediction",
    "FieldScore",
    "GoldField",
    "ScoreReport",
    "build_gold_set",
    "oracle_predictions",
    "score",
]
