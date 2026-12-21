"""Per-type matching rules: given a gold value and a predicted value (both raw strings), do they match?

One rule per field type, each using the normalizers so the matching logic for a type lives in one place.
These operate on *present* values only; presence bookkeeping (TP/FP/FN) is the scorer's job.
"""

from __future__ import annotations

from docintel.eval import normalize as norm
from docintel.schema import FieldType

# Durations within this relative tolerance count as equal, to absorb the 360-vs-365
# (12 months vs 1 year) ambiguity without matching genuinely different terms.
_DURATION_REL_TOL = 0.05
# Entity name-sets match when their Jaccard overlap is at least this.
_ENTITY_JACCARD = 0.5


def values_match(field_type: FieldType, gold_raw: str | None, pred_raw: str | None) -> bool:
    """Does the predicted value match the gold value, under this type's rule?

    When the *gold* answer can't be parsed into its type (CUAD sometimes stores off-format values, e.g. a
    bare date in a duration column), we fall back to exact normalized-text equality — so a correct
    extraction that merely couldn't be parsed is never scored wrong (this is what keeps the oracle at 1.0).
    """
    match field_type:
        case FieldType.DATE:
            g, p = norm.normalize_date(gold_raw), norm.normalize_date(pred_raw)
            return (g == p) if g is not None else _text_eq(gold_raw, pred_raw)
        case FieldType.DURATION:
            g_d, p_d = norm.normalize_duration(gold_raw), norm.normalize_duration(pred_raw)
            return _duration_match(g_d, p_d) if g_d is not None else _text_eq(gold_raw, pred_raw)
        case FieldType.CATEGORICAL:
            g, p = norm.normalize_jurisdiction(gold_raw), norm.normalize_jurisdiction(pred_raw)
            return (g == p) if g is not None else _text_eq(gold_raw, pred_raw)
        case FieldType.ENTITY:
            g_e, p_e = norm.normalize_entity_names(gold_raw), norm.normalize_entity_names(pred_raw)
            return _entity_match(g_e, p_e) if g_e else _text_eq(gold_raw, pred_raw)
        case FieldType.CLAUSE_PRESENCE:
            # No value to compare: presence agreement is decided by the scorer.
            return True


def _text_eq(a: str | None, b: str | None) -> bool:
    na, nb = norm.normalize_text(a), norm.normalize_text(b)
    return bool(na) and na == nb


def _duration_match(g: int | str | None, p: int | str | None) -> bool:
    if g is None or p is None:
        return False
    if isinstance(g, str) or isinstance(p, str):  # PERPETUAL sentinel
        return g == p
    tol = max(g, p) * _DURATION_REL_TOL
    return abs(g - p) <= tol


def _entity_match(gold: frozenset[str], pred: frozenset[str]) -> bool:
    if not gold or not pred:
        return False
    inter = len(gold & pred)
    union = len(gold | pred)
    return union > 0 and inter / union >= _ENTITY_JACCARD


def evidence_overlap(quote: str | None, gold_spans: tuple[str, ...]) -> float:
    """Word-level Jaccard of a predicted evidence quote against the best-matching gold span (0..1).

    This measures grounding quality: did the model cite text that actually matches the labelled clause?
    """
    if not quote or not gold_spans:
        return 0.0
    pred_tokens = set(norm.normalize_text(quote).split())
    if not pred_tokens:
        return 0.0
    best = 0.0
    for span in gold_spans:
        span_tokens = set(norm.normalize_text(span).split())
        if not span_tokens:
            continue
        inter = len(pred_tokens & span_tokens)
        union = len(pred_tokens | span_tokens)
        if union:
            best = max(best, inter / union)
    return best
