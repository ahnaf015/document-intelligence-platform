# Results log

Every evaluation run, including the ones that didn't work. Newest at the top within each section.
Numbers are the source of truth for the README and the write-up.

## Reference: published CUAD baselines

See [`cuad_baselines.md`](cuad_baselines.md). Best published (fine-tuned span extractors, different task):
**AUPR 48.2** (RoBERTa-large), **Precision@80%Recall 44.0** (DeBERTa-xlarge). We report per-field
precision/recall/F1 + hallucination rate instead, because ours is a zero-shot value-extraction setup, not span
highlighting — not directly comparable.

## Extraction runs

_None yet. First run lands in M3 (single-call full-context extraction on CUAD text, OpenAI vs Anthropic)._

| Date | Run id | Model | Split | Config | Macro P | Macro R | Macro F1 | Halluc. rate | $/contract | Notes |
|---|---|---|---|---|---|---|---|---|---|---|

## Parser study

_None yet (M5)._

## Validation ablations

_None yet (M4)._
