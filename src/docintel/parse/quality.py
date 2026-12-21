"""Parse-quality metric: character error rate (CER) of extracted text against a reference.

CER = Levenshtein edit distance / reference length, in [0, ∞) but normally [0, 1]: 0 is a perfect read, ~1 is
"nothing usable." We score parse quality *separately* from downstream extraction F1 so we can tell a parsing
failure (the text never arrived) apart from an extraction failure (the text arrived but the model misread it).

Text is normalized first — lowercased, whitespace collapsed — because we care whether the *words* survived,
not whether the parser preserved exact spacing or line breaks. rapidfuzz computes the edit distance in C++.
"""

from __future__ import annotations

import re

from rapidfuzz.distance import Levenshtein


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def char_error_rate(hypothesis: str, reference: str) -> float:
    """CER of ``hypothesis`` vs ``reference`` after whitespace/case normalization.

    Returns 0.0 for a perfect match. If the reference is empty, returns 0.0 when the hypothesis is also empty
    and 1.0 otherwise (the parser invented text where there was none).
    """
    hyp, ref = _norm(hypothesis), _norm(reference)
    if not ref:
        return 0.0 if not hyp else 1.0
    return Levenshtein.distance(hyp, ref) / len(ref)
