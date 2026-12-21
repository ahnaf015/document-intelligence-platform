"""Grounding: is a model's evidence quote actually in the source contract?

The extraction schema asks the model to cite a VERBATIM quote for every present field. Grounding checks
that promise against the contract text itself — no gold needed — so it is a signal we can act on at
inference time, in production, on a document we have never scored.

The score is in ``[0, 1]``:

- A normalized **substring** match (the model copied text that is really there) scores ``1.0`` — the
  designed happy path.
- Otherwise we fall back to **token recall**: the fraction of the quote's distinct words that appear
  anywhere in the contract. A quote the model invented, or stitched together from outside the document,
  loses recall here; a quote with one paraphrased or elided word barely does.

Token recall ignores word order, so a very short quote of only common words could score high by luck.
That is an accepted limitation (documented in ADR-0004): the substring path carries the real grounding,
and extracted quotes are clause text, which is distinctive. A stricter fuzzy-window match is future work.
"""

from __future__ import annotations

from docintel.eval import normalize as norm

# A present field whose quote scores below this is treated as ungrounded. Chosen so a verbatim copy
# (1.0) and a near-verbatim quote with a word or two changed still pass, while an invented quote fails.
GROUNDING_MIN = 0.75


def prepare_source(text: str) -> tuple[str, frozenset[str]]:
    """Normalize a contract once into (normalized string, distinct-token set), reused across its fields."""
    source_norm = norm.normalize_text(text)
    return source_norm, frozenset(source_norm.split())


def grounding_score(
    quote: str | None,
    source_norm: str,
    source_tokens: frozenset[str],
) -> float:
    """Score how well ``quote`` is grounded in a contract (prepared via :func:`prepare_source`)."""
    q = norm.normalize_text(quote)
    if not q:
        return 0.0
    if q in source_norm:
        return 1.0
    q_tokens = set(q.split())
    if not q_tokens:
        return 0.0
    hits = sum(1 for t in q_tokens if t in source_tokens)
    return hits / len(q_tokens)


def is_grounded(score: float, minimum: float = GROUNDING_MIN) -> bool:
    """Does this grounding score clear the threshold?"""
    return score >= minimum
