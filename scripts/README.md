# Scripts

Command-line entry points, grouped by what they are for. Every script runs from the repository root and loads
settings from `.env`. Most analysis scripts read from the on-disk run cache or DuckDB, so re-running them is cheap
and makes no new model calls.

## Setup (run once)

| Script | What it does |
|---|---|
| `download_cuad.sh` | Fetch CUAD v1 from Zenodo into the gitignored `data/` folder (records source and license). |
| `make_splits.py` | Write the locked, seeded `dev` / `test` / `pool` split manifests into `data/splits/`. |
| `eda_cuad.py` | Exploratory data analysis: category frequency, positive rates, document lengths. Writes `docs/eda_report.md`. |

## Core pipeline

| Script | What it does |
|---|---|
| `run_extraction.py` | **The main entry point.** Run one extraction pass over a split, score it, persist to DuckDB, and append to `docs/results.md`. Flags: `--provider {mock,openai,anthropic}`, `--grounding {off,flag,enforce,repair}`, `--prompt`, `--fewshot`, `--glossary`. |
| `run_oracle.py` | Feed the gold labels back through the scorer and confirm it reports a perfect 1.000. This is how the evaluation harness is validated before trusting any model number. |

## Analysis and experiments

Each of these answers one question and writes a chart or a section of `docs/results.md`. They operate on stored runs,
so they cost nothing to re-run.

| Script | Question it answers |
|---|---|
| `model_curve.py` | Cost vs quality across four models. Writes `docs/model_curve.png`. |
| `confidence_curve.py` | Selective prediction: precision at coverage from the model's own confidence. Writes `docs/confidence_curve.png`. |
| `date_metric.py` | Re-scores date fields under a relative-date-aware lens to separate real errors from the CUAD gold-label artifact. |
| `verifier_eval.py` | How well a cheap verifier pass catches grounded hallucinations. |
| `fewshot_eval.py` | The effect of few-shot exemplars mined from the reserve split. |
| `parse_study.py` | Parsing study: text layer vs OCR vs vision on clean and degraded documents, by cost, speed, and downstream F1. Writes `docs/parse_study.*`. |

## Typical first run

```bash
scripts/download_cuad.sh
python scripts/make_splits.py
python scripts/run_extraction.py --provider mock --split dev --mock-mode perfect   # no API key needed
```
