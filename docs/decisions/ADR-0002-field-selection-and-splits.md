# ADR-0002 — Target fields and evaluation splits

- **Status:** accepted
- **Date:** 2026-12-21
- **Milestone:** M1

## Context

CUAD has 41 clause categories. Extracting and scoring all 41 would be expensive to iterate on and would dilute the
story with near-duplicates. We need a subset that (a) covers every *type* of value so the per-type scoring work is
exercised, (b) includes both easy and hard cases, and (c) spans the frequency range so precision/hallucination
behaviour is measurable on common *and* near-absent clauses. We also need splits that make reported metrics
trustworthy and reproducible. Evidence: `docs/eda_report.md` (positive rates, document lengths).

## Decision — 16 target fields

Chosen to cover all five field types (`src/docintel/schema/fields.py` is the source of truth):

| Type | Fields (corpus positive rate) |
|---|---|
| entity | Parties (100%), Document Name (100%) |
| date | Agreement Date (92%), Expiration Date (81%), Effective Date (76%) |
| duration | Renewal Term (35%), Notice to Terminate Renewal (22%), Warranty Duration (15%) |
| categorical | Governing Law (86%) |
| clause-presence | Anti-Assignment (73%), Cap on Liability (54%), Audit Rights (42%), Change of Control (24%), Non-Compete (23%), Uncapped Liability (22%), Source Code Escrow (3%) |

Deliberate choices:
- **Cap on Liability + Uncapped Liability** are semantic opposites — a test of understanding vs keyword-matching.
- **Change of Control** (rare, subtle) vs **Governing Law** (common, easy) is the headline "where it's strong vs weak".
- **Source Code Escrow (3%)** is a deliberate *hallucination-stress* field: on ~4–5 positives in the test set, almost
  any positive prediction is a false positive, so it pressures precision. Reported with its support count.

## Decision — splits: dev 50 / test 150 / pool 310

- **Three** splits, not two. `pool` (reserve) exists so few-shot exemplars drawn later never leak from dev or test.
- **dev (50)** for iteration; **test (150)** locked and touched only for final reported numbers.
- **Selection:** a deterministic multi-seed search (`scripts/make_splits.py`, 4000 seeds) picks the split whose dev
  and test per-field positive rates — and document-length buckets — stay closest to the full corpus. Chosen seed
  2825; worst-case test field-rate deviation from corpus is **3.7%** (see `data/splits/split_report.md`).
- Manifests are committed JSON (`data/splits/*.json`) so splits are identical on every machine and in CI, even though
  the raw CUAD data is gitignored.
- On the test set we will report **bootstrapped confidence intervals**, not bare point estimates, because several
  fields are rare (small support → wide error bars that must be shown honestly).

## Options considered

- *All 41 categories* — rejected: expensive iteration, redundant, dilutes the narrative.
- *Only the 8 value categories* — rejected: misses the clause-presence precision/hallucination story entirely.
- *Two-way split (dev/test)* — rejected: few-shot examples would have to come from dev or test, risking leakage.
- *Pure random split* — rejected: an unlucky draw could skew a rare field's rate and make metrics unrepresentative.

## Consequences

- **Easier:** representative, reproducible evaluation; a clear per-type and per-frequency story; cheap iteration on 50.
- **Cost accepted:** rare fields (Source Code Escrow, Warranty Duration) have small test support → wide CIs. We accept
  this and *report* the uncertainty rather than hiding it. We are not scoring the other 25 categories.
- **Revisit when:** we want tighter CIs on rare fields (enlarge test from the pool, keeping the split seed logic) or
  decide to extend coverage toward all 41.

## Interview note

"I picked 16 of CUAD's 41 clauses to cover all five value types and the full frequency range — including a 3%-rare
clause on purpose, to stress hallucination. I split dev/test/pool with a seed search that keeps each field's positive
rate within ~4% of the corpus, committed the manifests for reproducibility, and report bootstrapped confidence
intervals because some fields are rare."
