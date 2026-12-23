# Document Intelligence Platform

Turns commercial contracts into **validated, grounded JSON records**, and measures the result against
[CUAD](https://www.atticusprojectai.org/cuad)'s expert labels — reporting per-field precision/recall, a
hallucination rate, and the dollar cost of each point of accuracy.

Anyone can call an LLM and get JSON back. The hard, interesting part is knowing **how good it is, where it fails,
and what it costs** — and being able to *prove* it. This project is built eval-first: the scorer existed before the
first model call, and every claim below is an ablation you can reproduce.

> **🔗 Live demo:** **[docintel-demo.onrender.com](https://docintel-demo.onrender.com)** — the real pipeline's
> output on sample contracts: extracted values, cited evidence, per-field confidence, and grounding badges.
> *(Free tier: the first load after idle can take ~30–50s to wake.)*

> **Status:** Core project complete. Provider-agnostic extraction + a 4-layer validation stack (`v0.1.0-m4`), a
> parsing study (text-layer vs OCR vs vision, `v0.2.0-m5`), and five evaluated improvement techniques
> (consistency, confidence/selective-prediction, verifier, few-shot, domain-vocabulary context engineering) — all
> measured, plus a live demo. See [`docs/results.md`](docs/results.md). The running build log is
> [`docs/BUILD_JOURNAL.md`](docs/BUILD_JOURNAL.md); the roadmap is [`docs/BUILD_PLAN.md`](docs/BUILD_PLAN.md).

## Headline results

16 target fields across 5 types, zero-shot, one full-context call per contract. Scores on the **held-out 150-contract
test set** (locked from the start, run once); two cheap-tier models, same pipeline, same prompt:

| Model | macro-F1 (95% CI) | macro-P | macro-R | hallucination | ungrounded citations | cost / contract |
|---|--:|--:|--:|--:|--:|--:|
| `claude-haiku-5-5` (zero-shot) | **0.741** (0.69–0.77) | 0.73 | 0.77 | 12.1% | **0 / 1234** | $0.0259 |
| `claude-haiku-5-5` (few-shot) | 0.763 (0.72–0.79) | 0.74 | 0.81 | 13.7% | 1 / 1282 | $0.0277 |
| `gpt-4o-mini` (zero-shot) | 0.654 (0.61–0.69) | 0.67 | 0.67 | 15.5% | 60 / 1202 | $0.0026 |

The interesting number isn't the F1 — it's the **10× cost gap for ~+0.09 F1**, that the dev→test drop was tiny
(Haiku 0.775→0.741, gpt-4o-mini 0.659→0.654, so no overfitting), and that **Haiku never once cited text that wasn't
in the contract** across 1234 held-out fields. Few-shot (one exemplar per field, mined from a reserved split) adds a
small, honest **+0.022** held-out — concentrated on the liability clauses it was designed for; the dev gain was
+0.063, so I report the held-out number, not the dev one. These are zero-shot value-extraction scores and are
**not** comparable to CUAD's fine-tuned span-detection baselines — see
[`docs/cuad_baselines.md`](docs/cuad_baselines.md).

### Cost/quality curve — bigger isn't better

Four models on dev, F1 vs $/contract:

![Model cost/quality curve](docs/model_curve.png)

**gpt-4o is Pareto-dominated by Haiku** — lower F1 (0.756 vs 0.775) at higher cost ($0.044 vs $0.026). The knee is
Haiku (≈93% of Sonnet's F1 at ⅓ the cost); Sonnet (0.831) is the ceiling for a premium mode. The recommendation is
to ship Haiku and skip the "frontier" OpenAI model — a conclusion you only reach by measuring, not assuming.

### Selective prediction — a shippable operating point

A 0.78 average isn't a product; knowing *which* outputs to trust is. Each field carries a calibrated `confidence`,
and the 0.9+ bucket is **62% of predictions at 92% accuracy**. Thresholding it turns the average into a knob:

![Selective prediction curve](docs/confidence_curve.png)

> **Auto-accept ~73% of fields at 90% precision; route the uncertain 27% to a human.** That's the difference between
> a demo metric and a pipeline you can deploy — for the cost of one extra output field.

## Why eval rigor is the point: three times a metric lied

The whole project is an argument that **you cannot trust an aggregate metric you haven't drilled into.** Four
findings, each from reading the actual rows behind a surprising number:

1. **A 15% "hallucination" rate that mostly wasn't.** On date fields the model kept "inventing" effective dates —
   but the predictions were real relative dates like `"upon execution"` and `"the date of last signing"` that
   CUAD's gold only records as concrete calendar dates. Most of the date-field hallucination is a **gold-definition
   artifact**, not fabrication. (The clause-presence hallucination rate, ~0–5%, *is* trustworthy.)
2. **An F1 of 0.00 that was a matcher bug.** Renewal Term scored zero despite the model extracting the term
   correctly — `"successive two-year terms"` vs gold `"successive 2 years"`. The normalizer couldn't read
   spelled-out numbers or a digit glued to its unit by punctuation. Fixing it (test-first): Renewal Term F1
   **0.00 → 0.82**.
3. **A validation layer that suppressed correct answers.** Grounding-enforce raised precision but dipped F1 —
   because it dropped correct clause calls backed by a *paraphrase* instead of a verbatim quote. That finding is
   what motivated the repair layer.
4. **The "modern" parser was the worst — because it refused.** In the parsing study, gpt-4o-mini vision returned
   *"I can't assist with that"* on **32–36% of page images**, making the cheap multimodal model the slowest, only-
   paid, and least reliable parser. Free OCR matched it on degraded docs; the humble text layer beat everything on
   clean ones. (Also: near-perfect OCR, CER 0.013, still cost ~20 F1 points — so CER is a poor proxy for extraction
   quality, which is why the study scores them on separate axes.)

Full write-ups: [`docs/BUILD_JOURNAL.md`](docs/BUILD_JOURNAL.md) (entries 8, 10, 11, 14).

## How it works

```
contract .txt
    │
    ▼
 prompt (built from the field registry — never leaks the filename)
    │
    ▼
 LLMProvider  ──►  OpenAI (Structured Outputs) │ Anthropic (tool-use) │ Mock (no key)
    │                                              └─ content-addressed response cache
    ▼
 ContractExtraction  (Pydantic, generated from the 16-field registry)
    │
    ▼
 ┌─ Validation stack (gold-free, runs in production) ─────────────────┐
 │  L1 structure  → Pydantic types/enums                              │
 │  L2 semantics  → one normalizer per type (dates→ISO, durations→days)│
 │  L3 grounding  → is the cited quote actually in the contract?      │
 │  L4 repair     → re-ask ungrounded fields; recover / drop / flag   │
 └────────────────────────────────────────────────────────────────────┘
    │
    ├──►  DuckDB  (runs · llm_calls · predictions · scores — the real artifact)
    └──►  Scorer  →  per-field P/R/F1, hallucination rate, bootstrapped CIs  →  docs/results.md
```

A single config flag swaps providers; nothing above the provider seam imports a vendor SDK. The mock provider lets
the entire pipeline — and its tests — run with no API keys.

## The validation stack, measured

Every layer is **gold-free** (it never sees the answer key, so it works on a new contract in production), and every
layer's effect is an **ablation**, not an assertion. On `gpt-4o-mini` (dev50):

| mode | macro-P | macro-R | macro-F1 | hallucination |
|---|--:|--:|--:|--:|
| off (baseline) | 0.705 | 0.650 | 0.659 | 15.0% |
| grounding `enforce` (drop ungrounded) | 0.735 | 0.629 | 0.650 | 14.2% |
| **grounding `repair`** (re-ask ungrounded) | **0.739** | **0.636** | **0.656** | 14.2% |

- **Grounding is a model-dependent safety net.** It flagged **0 of 418** present fields on `claude-haiku-5-5`
  (every citation is real) and **11 of 404** on `gpt-4o-mini` (phantom citations).
- **Repair beats enforce** on precision, recall *and* F1. Challenged on its 11 ungrounded claims, the model
  conceded 10 (flipped to absent) and salvaged 1 with a real quote — so repair keeps enforce's +precision while
  recovering the recall enforce threw away, for ~$0.004 and two extra calls. Nothing is ever dropped unsurfaced:
  a still-ungrounded field is kept and flagged **low-confidence** for review.

Strategy and the full numbers: [`docs/decisions/ADR-0004-validation-strategy.md`](docs/decisions/ADR-0004-validation-strategy.md).

## Quickstart

```bash
make setup                      # uv venv + dev deps + pre-commit hooks (fetches Python 3.12)
make check                      # the full gate: ruff + mypy strict + pytest (139 tests)

scripts/download_cuad.sh        # fetch CUAD v1 from Zenodo (CC BY 4.0; lands in gitignored data/)
python scripts/make_splits.py   # write the locked dev/test/pool splits

# Run an extraction pass + score it (no keys needed for the mock provider):
python scripts/run_extraction.py --provider mock --split dev --mock-mode perfect

# With a real provider (set OPENAI_API_KEY / ANTHROPIC_API_KEY in .env):
python scripts/run_extraction.py --provider anthropic --split dev --grounding repair
```

`--grounding {off,flag,enforce,repair}` selects the validation mode; results land in DuckDB and
[`docs/results.md`](docs/results.md). Runs are content-addressed cached, so re-scoring an ablation costs nothing.

## Decision log

This project is built to be *defended*, not just run. Design decisions live as ADRs:

- [ADR-0001 — Tooling and project foundations](docs/decisions/ADR-0001-tooling-and-foundations.md)
- [ADR-0002 — Target fields and evaluation splits](docs/decisions/ADR-0002-field-selection-and-splits.md)
- [ADR-0003 — Scoring methodology](docs/decisions/ADR-0003-scoring-methodology.md)
- [ADR-0004 — Validation strategy](docs/decisions/ADR-0004-validation-strategy.md)
- [ADR-0005 — Parsing strategy](docs/decisions/ADR-0005-parsing-strategy.md)

The [build journal](docs/BUILD_JOURNAL.md) is the narrative: what was built, what was decided, and what each
surprising number turned out to mean.

## Stack

Python 3.12 · `uv` · Pydantic · DuckDB · OpenAI + Anthropic SDKs · Phoenix/OpenInference tracing (lazy, optional) ·
ruff + mypy (strict) + pytest · GitHub Actions CI. 139 tests; the eval harness is validated by feeding gold back in
and confirming it reads exactly 1.000.

## Roadmap

M5 ✓ — parsing study (text-layer vs OCR vs vision-LLM, clean vs degraded, as a cost/quality curve).
Improvement techniques ✓ — consistency, confidence/selective-prediction, verifier, few-shot, and a
domain-vocabulary glossary, each measured one at a time (see `docs/results.md` and the build journal).
M6 ✓ — [live demo](https://docintel-demo.onrender.com): a containerized FastAPI app (Docker on Render) serving the
pipeline's precomputed output — no API key, no model calls at runtime, so it's free and can't be abused. See
[`demo/`](demo/) and [`docs/BUILD_PLAN.md`](docs/BUILD_PLAN.md).

## License

Code: [MIT](LICENSE). CUAD data is CC BY 4.0 and is **not** committed to this repo (re-downloadable via
`scripts/download_cuad.sh`).
