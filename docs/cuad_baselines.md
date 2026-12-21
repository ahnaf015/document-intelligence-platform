# CUAD published baselines — and why we don't compare to them head-to-head

Recorded in M1 so we can position our results in context (and answer the obvious interview question
"how does this compare to the state of the art?"). Source: Hendrycks et al., *CUAD: An Expert-Annotated
NLP Dataset for Legal Contract Review*, arXiv:2103.06268 (NeurIPS 2021 Datasets & Benchmarks), read via the
ar5iv HTML, plus the official GitHub README and the HuggingFace dataset card.

## How the paper evaluates

- **Task:** extractive span selection, modelled on SQuAD 2.0 — one question per clause category; the model
  predicts the start/end of the span to **highlight**, or predicts "no answer". Only clause **highlighting** is
  benchmarked; the Yes/No answers CUAD also ships are **not** scored in the paper.
- **Match rule:** a predicted span is correct when word-level **Jaccard similarity ≥ 0.5** with a gold highlight
  (lower-cased, punctuation removed). For "Parties", a gold segment that is a substring of the prediction also counts.
- **Metrics:** **AUPR** (area under the precision-recall curve, sweeping the confidence threshold) and
  **Precision @ 80% / 90% Recall**.
- **Split:** 510 contracts → **408 train / 102 test** (80/20). 13,101 labelled clauses total.

## Headline results (paper Table 2, %)

| Model | AUPR | P@80%R | P@90%R |
|---|---:|---:|---:|
| BERT-base | 32.4 | 8.2 | 0.0 |
| ALBERT-xxlarge | 38.4 | 31.0 | 0.0 |
| RoBERTa-base | 42.6 | 31.1 | 0.0 |
| RoBERTa-base + contracts pretraining | 45.2 | 34.1 | 0.0 |
| **RoBERTa-large** | **48.2** | 38.1 | 0.0 |
| **DeBERTa-xlarge** | 47.8 | **44.0** | **17.8** |

**Best:** the paper calls **DeBERTa-xlarge** best — top P@80%R (44.0) and the only non-zero P@90%R (17.8).
Note it does **not** top AUPR; **RoBERTa-large leads AUPR (48.2)**. So "best" depends on the metric, which is a
useful nuance. These are all **fine-tuned** models (~300M–900M params). There is **no official public leaderboard**
with higher numbers.

## Why our numbers are NOT directly comparable (and what we report instead)

Our system is a **different task formulation**, on purpose:

| | CUAD paper | This project |
|---|---|---|
| Model | fine-tuned on 408 contracts | **zero-shot** LLM (no CUAD training) |
| Output | highlight a span | **normalised derived value** + evidence quote |
| Clause fields | span highlight, Jaccard ≥ 0.5 | **presence** (yes/no) + grounding of the quote |
| Value fields (dates, parties, law) | span highlight | parsed/normalised, then type-specific match |
| Metric | AUPR, P@recall | **per-field precision/recall/F1 + hallucination rate + bootstrap CIs** |

So we treat the paper's numbers as **context, not a target**: a fine-tuned span-extractor and a zero-shot
value-normalising LLM are solving related but distinct problems. Where a genuine apples-to-apples comparison is
possible (e.g. our presence detection vs their highlighting on the same categories), we'll note it explicitly and
flag the setup differences rather than claim a false win.

**Interview line:** "The published baselines are fine-tuned span extractors scored on Jaccard overlap, best AUPR
48.2 and best precision-at-80%-recall 44.0. I built a zero-shot value-extraction system with grounding, which is a
different task, so I report per-field precision/recall and a hallucination rate rather than claiming to beat a number
that measures something else."
