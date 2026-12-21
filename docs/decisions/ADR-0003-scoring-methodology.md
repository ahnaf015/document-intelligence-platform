# ADR-0003 — Scoring methodology

- **Status:** accepted
- **Date:** 2026-12-21
- **Milestone:** M2

## Context

CUAD labels are highlighted text spans with normalized derived answers; our system outputs normalized values
plus an evidence quote. To measure quality we need (a) a rule for when a predicted value matches gold, which
differs by field type, and (b) aggregate metrics that reward correctness and *punish hallucination* honestly.
This is the ruler; it is built and unit-tested before any LLM call.

## Decision

**Scoring unit:** one `(contract, field)`. Outcomes:

| gold | predicted | value | outcome |
|---|---|---|---|
| present | present | matches | TP |
| present | present | mismatch | FP **and** FN (a wrong extraction is both) |
| present | absent | — | FN |
| absent | present | — | FP (hallucination) |
| absent | absent | — | TN (not in P/R) |

**Per-type matching rules** (one normalizer + matcher per type, in `docintel.eval`):
- **date** → parse to ISO `YYYY-MM-DD` (handles `m/d/yy`, `m/d/yyyy`, day-first, month names, `perpetual`); exact.
- **duration** → normalize to days (1y=365, 1mo=30); match within **5% tolerance** to absorb the 360-vs-365
  (12 months vs 1 year) ambiguity, while keeping genuinely different terms apart.
- **categorical** (governing law) → canonicalize (strip "State of", fold punctuation, expand US abbreviations); exact.
- **entity** (parties) → split into canonical name sets (drop aliases and corporate suffixes); match on
  **Jaccard ≥ 0.5** of the name sets.
- **clause-presence** → no value; presence agreement alone decides TP/FP/FN.
- **Fallback:** when a *gold* answer can't be parsed into its type (CUAD sometimes stores off-format values, and
  annotators use `[]` placeholders for partial dates), fall back to exact normalized-text equality — so a correct
  extraction is never scored wrong merely because the gold was unparseable. Measured coverage on the test split:
  ~91%+ of value gold parses cleanly; the remainder are partial dates handled by the fallback.

**Metrics:** per field — precision, recall, F1, **hallucination rate** (fraction of gold-absent contracts predicted
present), and **evidence overlap** (word-Jaccard of the cited quote vs the gold span — grounding quality). Rollups by
type and overall, both **macro** (mean over fields) and **micro** (pooled counts). Precision/recall are defined as 1.0
when their denominator is 0 (nothing to predict / nothing predicted), so a correctly-empty field isn't punished.

**Uncertainty:** report **bootstrapped 95% confidence intervals** (resample contracts with replacement) on F1, per
field and for the macro average — because several fields are rare and the point estimate alone would overstate
certainty.

## Options considered

- *Exact string match for everything* — rejected: punishes trivially-different-but-correct values (date formats,
  "State of Delaware" vs "Delaware"), measuring formatting instead of correctness.
- *CUAD's Jaccard≥0.5 span rule* — rejected as the primary rule: we output normalized values, not spans; but we reuse
  the Jaccard idea for entity name sets and for evidence overlap.
- *Point estimates only* — rejected: hides the real uncertainty on rare fields.

## Consequences

- **Easier:** correctness is measured, not formatting; hallucination is a first-class number; uncertainty is explicit.
- **Cost accepted:** the 5% duration tolerance and Jaccard≥0.5 entity threshold are judgement calls — documented, and
  easy to tune. The text-fallback means a few partial-gold cases are matched on text, not semantics.
- **Revisit when:** we want per-party precision/recall for Parties (set-level rather than boolean), or stricter
  date-granularity rules for partial gold.

## Interview note

"I scored each field by type — dates parsed to ISO, durations to days with a small tolerance, jurisdictions
canonicalized, parties as name-set overlap — and treated a wrong value as both a false positive and false negative. I
report a hallucination rate on contracts where the clause is truly absent, and bootstrapped confidence intervals
because some clauses are rare. I validated the whole scorer by feeding gold back in and confirming it reads exactly
1.0 on the real test set."
