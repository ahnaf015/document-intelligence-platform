# Document Intelligence Platform

[![CI](https://github.com/ahnaf015/document-intelligence-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/ahnaf015/document-intelligence-platform/actions/workflows/ci.yml)
[![Live demo](https://img.shields.io/badge/live%20demo-online-2ea44f)](https://docintel-demo.onrender.com)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![Tests](https://img.shields.io/badge/tests-144%20passing-2ea44f)

Turn messy commercial contracts into clean, validated JSON, and prove how good the result is. The pipeline pulls 16
structured fields out of each contract, checks every answer against the source text, and scores itself against expert
legal labels: precision, recall, hallucination rate, and the dollar cost of each point of accuracy.

> ### Live demo: [docintel-demo.onrender.com](https://docintel-demo.onrender.com)
> See real pipeline output on sample contracts: extracted values, the cited evidence, each field's confidence, a
> grounded check, and a side-by-side comparison with the expert label. (Free hosting tier, so the first load after a
> quiet period can take 30 to 50 seconds to wake up.)

## Demo

[![Watch the walkthrough](docs/demo_poster.png)](docs/demo.mp4)

A 90-second walkthrough of the dashboard: the held-out results, the grounding and expert-label checks, and the cost
and calibration views. Click the image to play.

## What this is, in plain terms

Most company data lives in documents, not databases, and turning it into structured records is easy to start and hard
to trust. An LLM will happily return JSON that looks right and is quietly wrong. This project treats the "is it
actually right?" question as the real work. The evaluation harness was written before the first model call, so every
number below is a measurement you can reproduce, not a guess.

## At a glance

* **0.741 macro-F1** on a locked, held-out set of 150 contracts (model: `claude-haiku-5-5`, zero-shot).
* **$0.026 per contract**, roughly 10x cheaper than the frontier model it keeps pace with.
* **Zero ungrounded citations** across 1,234 held-out fields: every quote the model cited was genuinely in the
  contract.
* **Auto-accept 73% of fields at 90% precision** using the model's own confidence score, and send the rest to a human.
* 144 automated tests, strict type checking, and green CI.

## Results (held-out test set, 150 contracts)

16 fields across 5 types, zero-shot, one call per contract. The test set was locked from day one and scored twice,
total, so these numbers reflect generalisation, not tuning.

| Model | macro-F1 (95% CI) | precision | recall | hallucination | ungrounded citations | cost / contract |
|---|--:|--:|--:|--:|--:|--:|
| `claude-haiku-5-5` (zero-shot) | **0.741** (0.694 to 0.770) | 0.73 | 0.77 | 12.1% | **0 / 1234** | $0.026 |
| `claude-haiku-5-5` (few-shot) | 0.763 (0.72 to 0.79) | 0.74 | 0.81 | 13.7% | 1 / 1282 | $0.028 |
| `gpt-4o-mini` (zero-shot) | 0.654 (0.61 to 0.69) | 0.67 | 0.67 | 15.5% | 60 / 1202 | $0.003 |

The story is not the F1 itself. It is that the cheap model holds its quality on data it never saw (dev to test drop of
only 0.034), that it never once cited text that was not in the contract, and that few-shot adds a small, honest 0.022
on held-out data (the dev gain was 0.063, so the reported number is the held-out one). These are zero-shot
value-extraction scores and are **not** comparable to CUAD's fine-tuned span-detection baselines. See
[`docs/cuad_baselines.md`](docs/cuad_baselines.md).

## The real work is the evaluation, and three times it caught the metric lying

The project is one long argument that you cannot trust an aggregate number you have not looked behind. Each of these
came from reading the actual rows under a surprising result:

1. **A scary hallucination rate that mostly was not fabrication.** On date fields the model kept "inventing" dates,
   but the predictions were real relative dates like "upon execution" that the benchmark only records as calendar
   dates. Most of the date-field hallucination is a gold-label artifact, not the model making things up. The
   clause-presence hallucination rate, around 0 to 5%, is the trustworthy signal.
2. **An F1 of 0.00 that was a bug in the scorer, not the model.** Renewal Term scored zero while the model was right
   ("successive two-year terms" vs the gold "successive 2 years"); the normaliser could not read spelled-out numbers.
   A test-first fix took it from 0.00 to 0.82.
3. **The newest, most expensive parser was the worst, because it refused.** In the parsing study, the vision model
   returned "I can't assist with that" on 32 to 36% of page images, making it the slowest, only-paid, least reliable
   option. Free OCR matched it on degraded scans, and the plain text layer beat everything on clean documents.

Full write-ups are in the [build journal](docs/BUILD_JOURNAL.md).

## Cost vs quality: bigger is not better

Four models measured on the dev set, F1 against cost per contract:

![Model cost and quality curve](docs/model_curve.png)

GPT-4o is dominated by Haiku on both axes: lower quality (0.756 vs 0.775) **and** higher cost ($0.044 vs $0.026).
Haiku is the knee of the curve (about 93% of Sonnet's quality at a third of the cost), and Sonnet (0.831) is the
ceiling for a premium mode. Ship the cheap model and skip the frontier one: a conclusion you only reach by measuring.

## Trust: knowing which answers to rely on

An average score is not a product; knowing which outputs to trust is. Each field carries a calibrated confidence
score, and the top bucket (0.9 and up) is 62% of all predictions at 92% accuracy.

![Selective prediction curve](docs/confidence_curve.png)

> Auto-accept about 73% of fields at 90% precision, and route the uncertain 27% to a human. That is the difference
> between a demo metric and a pipeline you can deploy, for the cost of one extra output field.

## How it works

```
contract text
      |
      v
  prompt  (built from the 16-field registry; never leaks the filename)
      |
      v
  LLM provider  ->  OpenAI | Anthropic | Mock (runs with no API key)
      |                  + content-addressed response cache
      v
  Pydantic schema  (one object per field: present / value / evidence / confidence)
      |
      v
  Validation stack  (uses no answer key, so it also runs in production):
      1. structure    Pydantic types and enums
      2. semantics    normalise dates, durations, names, jurisdictions
      3. grounding    is the cited quote actually in the contract?
      4. repair       re-ask only the fields that failed grounding
      |
      +-->  DuckDB   every run, call, prediction, and score
      +-->  Scorer   per-field precision / recall / F1, hallucination rate, confidence intervals
```

One config flag swaps providers, and nothing above the provider seam imports a vendor SDK. The mock provider lets the
whole pipeline, and its test suite, run with no API keys.

## The validation stack, measured

Every layer works without the answer key (so it runs on a brand-new contract in production), and every layer's effect
is an ablation you can reproduce, not an assertion. On `gpt-4o-mini` (dev set):

| mode | precision | recall | F1 | hallucination |
|---|--:|--:|--:|--:|
| off (baseline) | 0.705 | 0.650 | 0.659 | 15.0% |
| grounding, enforce (drop ungrounded) | 0.735 | 0.629 | 0.650 | 14.2% |
| **grounding, repair (re-ask ungrounded)** | **0.739** | **0.636** | **0.656** | 14.2% |

* **Grounding is a safety net whose value depends on the model.** It flagged 0 of 418 present fields on
  `claude-haiku-5-5` (every citation real) and 11 of 404 on `gpt-4o-mini` (phantom citations).
* **Repair beats enforce** on precision, recall, and F1. Challenged on its 11 ungrounded claims, the model conceded
  10 and salvaged 1 with a real quote, so repair keeps the precision gain while recovering the recall that a plain
  drop would lose, for about $0.004 and two extra calls. Nothing is ever dropped silently: a field that still cannot
  be grounded is kept and flagged low-confidence for review.

Details: [`docs/decisions/ADR-0004-validation-strategy.md`](docs/decisions/ADR-0004-validation-strategy.md).

## Run it yourself

```bash
make setup                      # uv virtualenv + dev deps + pre-commit hooks (fetches Python 3.12)
make check                      # the full gate: ruff + mypy (strict) + pytest (144 tests)

scripts/download_cuad.sh        # fetch CUAD v1 from Zenodo (CC BY 4.0; lands in the gitignored data/ folder)
python scripts/make_splits.py   # write the locked dev / test / pool splits

# Run and score an extraction pass (no API key needed for the mock provider):
python scripts/run_extraction.py --provider mock --split dev --mock-mode perfect

# With a real provider (put OPENAI_API_KEY / ANTHROPIC_API_KEY in .env):
python scripts/run_extraction.py --provider anthropic --split dev --grounding repair
```

`--grounding {off,flag,enforce,repair}` selects the validation mode. Results are written to DuckDB and
[`docs/results.md`](docs/results.md). Every run is cached by content, so re-scoring an ablation costs nothing.

## Design decisions and build journal

This project is built to be explained, not just run. The design decisions live as short ADRs:

* [ADR-0001: Tooling and project foundations](docs/decisions/ADR-0001-tooling-and-foundations.md)
* [ADR-0002: Target fields and evaluation splits](docs/decisions/ADR-0002-field-selection-and-splits.md)
* [ADR-0003: Scoring methodology](docs/decisions/ADR-0003-scoring-methodology.md)
* [ADR-0004: Validation strategy](docs/decisions/ADR-0004-validation-strategy.md)
* [ADR-0005: Parsing strategy](docs/decisions/ADR-0005-parsing-strategy.md)

The [build journal](docs/BUILD_JOURNAL.md) is the narrative: what was built, what was decided, and what each
surprising number turned out to mean. The full per-field results are in [`docs/results.md`](docs/results.md).

## Tech stack

Python 3.12, `uv`, Pydantic, DuckDB, the OpenAI and Anthropic SDKs, optional Phoenix tracing, and FastAPI for the
demo. Quality gate: ruff, mypy (strict), and pytest (144 tests) on GitHub Actions CI. The eval harness is itself
tested by feeding the gold labels back in and confirming it scores a perfect 1.000.

## Project status

The core project is complete and measured end to end:

* Provider-agnostic extraction and a four-layer validation stack.
* A parsing study comparing the text layer, OCR, and a vision model on cost, speed, and downstream accuracy.
* Five improvement techniques evaluated one at a time: consistency checks, confidence and selective prediction, a
  verifier pass, few-shot prompting, and domain-vocabulary context engineering.
* A live demo on Render that serves precomputed output, so it needs no API key and cannot run up a bill.

## License

Code is released under the [MIT license](LICENSE). The CUAD dataset is licensed CC BY 4.0 and is **not** committed to
this repository; fetch it with `scripts/download_cuad.sh`.
