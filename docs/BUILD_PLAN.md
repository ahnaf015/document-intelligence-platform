# Build Plan — Document Intelligence Platform

> Status: **Complete** (2026-12-23). This is the original plan, kept as written on 2026-12-21.
> See "Outcome vs this plan" below for how the finished project differs from the first design.
> The running log of decisions and changes is in [`BUILD_JOURNAL.md`](BUILD_JOURNAL.md).

## Outcome vs this plan

The project is finished. The first half followed the plan closely; the second half was delivered more leanly than
first designed, which is itself a deliberate call (keep Project 1 lean, spend polish budget on later projects).

* **M0 to M6 shipped as planned:** foundations, data and scoping, the gold scorer, provider-agnostic extraction, the
  four-layer validation stack, the parsing study, and a final locked-test-set evaluation.
* **Five improvement techniques were added after M6,** each measured one at a time: cross-field consistency checks,
  per-field confidence and selective prediction, a verifier pass, few-shot prompting, and a domain-vocabulary
  glossary. Results are in [`results.md`](results.md) and the build journal.
* **The API (M7), demo frontend (M8), and deploy (M9) became one leaner piece:** a precomputed FastAPI demo on
  Render, rather than an async-job API plus Cloud Run. The demo serves frozen pipeline output, so it makes no live
  model calls and needs no spend guards or secrets. Live demo: https://docintel-demo.onrender.com
* **The parsers studied were pypdf (text layer), Tesseract OCR, and a vision model,** not Docling or LlamaParse.
* **Write-up (M10) is done:** a recruiter-facing README, the build journal, and private interview notes.

The milestone detail below is preserved as the original plan.

## Goal

A pipeline that turns commercial contracts (PDF) into validated, grounded JSON records, measured against CUAD's
expert labels, with an honest account of quality, cost, and failure modes — served as a live demo.

## Portfolio context (why this project, built this way)

This is **Project 1 of a planned 3–4 project portfolio** for a 2027 **Applied AI Engineer** job search. The arc:

1. **Doc Intelligence** (this project) — extraction + evaluation rigor. The "I measure AI systems honestly" story.
2. **Enterprise Search / RAG** — the core retrieval competency.
3. **Multi-Step Agent** — the high-ceiling, differentiating capability.
4. **Working Backwards** — a bespoke build for 2–3 specific target companies (the anti-blend-in capstone).

Implications for how Project 1 is built:

- **It is difficulty 1/5. Keep it lean.** Depth and polish are budgeted for Projects 3 (agent) and 4 (bespoke),
  not here. Do the contract-specific work well, then stop; don't gold-plate.
- **The differentiator is eval rigor, not the idea.** Hundreds of candidates will build this same CUAD project from
  the same public list. What sets this one apart is the honest per-field P/R, the hallucination rate, the
  cost-vs-F1 parser curve, and the error analysis — so those get the real investment.
- **Clean seams, not a speculative platform.** Every project in the portfolio shares the same spine
  (eval harness, LLM-provider abstraction, DuckDB + tracing store, Docker/Cloud Run deploy). We do **not** build a
  shared library up front. We build Project 1 with those concerns behind clean module boundaries so they are
  *extractable*, then extract the shared platform when Project 2 begins and proves what it actually needs
  (extract-on-second-use / rule of three). The restraint is deliberate and is itself an interview talking point.

**Headline we optimize for:** *"I can tell you my recall on Change-of-Control clauses, exactly why it trails
Governing Law, and what each point of accuracy costs."*

## Principles

1. **Build the ruler before measuring.** The scorer is written and unit-tested before any LLM call.
2. **Lock the test set.** Iterate on a dev split; touch the test split only for final, reported numbers.
3. **Everything is reproducible.** Each run is identified by a config hash; LLM and parser outputs are cached.
4. **Cost is a first-class metric.** Every run records tokens, dollars, and latency next to precision and recall.
5. **Shippable at M4.** There is a tagged, self-contained, resume-worthy version before any parsing or infra work.
   Everything from M5 on is enhancement, not a prerequisite for the project to stand on its own.
6. **Clean seams for later extraction.** Reusable concerns (eval, provider, store, tracing) stay behind module
   boundaries so Project 2 can inherit them; no shared library is built speculatively in Project 1.
7. **Every milestone ends with a journal entry** (`BUILD_JOURNAL.md`) and ADRs for the decisions it made.

## Repository layout (target)

```
Document_Intelligence_Platform/
├── README.md
├── docs/
│   ├── BUILD_PLAN.md          # this file
│   ├── BUILD_JOURNAL.md       # chronological log: source material for the public write-up
│   ├── decisions/             # ADR-NNN-*.md, one per decision
│   └── results.md             # every eval run, including failures
├── data/                      # gitignored: raw CUAD, degraded scans, caches
├── src/docintel/
│   ├── data/                  # CUAD loader, splits, degradation generator
│   ├── schema/                # Pydantic extraction models + field registry (field → type → scorer)
│   ├── parsing/               # pypdf, Docling, LlamaParse, vision-LLM parsers behind one interface
│   ├── extraction/            # provider abstraction (OpenAI | Anthropic), prompts, extractor
│   ├── validation/            # semantic rules, grounding check, repair loop
│   ├── eval/                  # normalizers, matchers, scorer, reports
│   ├── store/                 # DuckDB schema + access
│   ├── observability/         # Arize Phoenix / OpenTelemetry tracing
│   └── api/                   # FastAPI app
├── web/                       # demo frontend
├── scripts/                   # CLI entry points (run_eval, build_degraded_set, ...)
├── tests/
├── Dockerfile · pyproject.toml (uv) · Makefile · .github/workflows/ci.yml
```

## Milestones

Each milestone has an **exit criterion**: we don't move on until it's met.

### M0 — Foundations ✅ complete (2026-12-21)
- uv project (Python 3.12), ruff, mypy, pytest, pre-commit, GitHub Actions CI, `.env.example`, Makefile.
- Journal + ADR template.
- **Exit:** `make check` (lint + types + tests) green locally and in CI.

### M1 — Data & scoping ✅ complete (2026-12-21)
- Download CUAD v1 (PDFs, txt, `master_clauses.csv`, SQuAD-style JSON). Record source, license (CC BY 4.0), checksum.
- EDA: category frequency, positive rate per category, contract-type distribution, doc length in tokens/pages.
- Choose **~12–15 target fields** covering all five field types (entity, date, duration, categorical, clause-presence),
  mixing easy (Governing Law) and hard (Change of Control, Uncapped Liability).
- Fixed, seeded splits stratified by contract type: **dev (~30)** for iteration, **test (~100)** locked.
- **Record CUAD's published baselines** (the CUAD paper's per-category AUPR with fine-tuned transformer models, and
  any public leaderboard numbers) so we can position our zero-shot-LLM-with-grounding setup against them and never be
  caught flat in an interview. Note explicitly that it is a different setup (zero-shot generation + normalization vs.
  fine-tuned extractive span selection), so numbers are contextualized, not naively compared.
- **Exit:** field list + splits committed; EDA findings in journal; baselines recorded; ADR on field selection.

### M2 — Gold records & scorer (no LLM yet) ✅ complete (2026-12-21)
- Convert CUAD spans → gold records per field.
- Normalizers (dates, durations → days, jurisdictions, party names) and per-type matchers.
- Scorer: per-field TP/FP/FN → precision / recall / F1, rolled up by field type; hallucination rate on
  clause-absent contracts; evidence-overlap score for clause fields.
- Sanity tests: oracle predictions score 1.0; empty predictions score 0 recall; hand-built edge cases.
- **Exit:** scorer fully unit-tested; ADR on matching rules.

### M3 — First end-to-end version — ✅ pipeline complete (2026-12-21); real-provider runs pending API keys
- Provider abstraction: OpenAI and Anthropic behind one interface, both using native structured outputs; switch via config.
- Pydantic extraction schema: every field carries `value`, `evidence_quote`, `page` (when known).
- Single-call, full-context extraction on CUAD `.txt` (parsers excluded on purpose, to isolate extraction quality).
- DuckDB tables: `runs`, `predictions`, `scores`, `llm_calls` (tokens, cost, latency).
- Response cache keyed by (prompt hash, model, params). Phoenix tracing on every LLM call.
- **Exit:** first per-field P/R table on dev, for both providers, in `results.md`.

### M4 — Validation layers
- Layer 1 shape: structured outputs + Pydantic types/enums.
- Layer 2 semantics: validators (date ordering, plausible ranges, normalized formats).
- Layer 3 grounding: evidence quote must fuzzy-match the source text; otherwise flag the field.
- Layer 4 repair: one retry with the validation error fed back; then mark low-confidence.
- Log which layer caught what; ablation run (validation on vs off).
- **Exit:** ablation numbers showing each layer's effect on precision; ADR on validation strategy.

### M5 — Parsing study
- Degraded subset: render dev/test PDFs to images, add skew, noise, blur, low DPI (seeded, reproducible).
- Parsers: pypdf (text-layer baseline), Docling (layout + OCR), LlamaParse, vision LLM on page images.
- Measure **parse quality** (character error rate vs CUAD txt) separately from **downstream extraction F1**,
  plus cost and latency per page, on both clean and degraded sets.
- **Exit:** cost-vs-F1 chart, default-parser decision with ADR.

### M6 — Iteration & final evaluation

> Status: complete. The final locked test run and per-field analysis are in `results.md`; five extra improvement
> techniques were evaluated on top (see "Outcome vs this plan").

- Model comparison (cost / F1 / latency) across OpenAI and Anthropic models.
- Long-document strategy: full-context vs chunk-and-retrieve, measured on the longest contracts.
- Prompt / field-grouping experiments; per-category error analysis (sample and classify failures).
- One **final run on the locked test split** with the chosen configuration.
- **Exit:** final results table + error analysis in `results.md`.

### M7 — API

> Status: delivered leanly inside the demo (see "Outcome vs this plan"). The precomputed demo serves a small
> read-only JSON API; the async-job upload API below was intentionally not built, to keep Project 1 lean.

- FastAPI: `POST /extract` (upload -> job), `GET /jobs/{id}`, `GET /runs`, `GET /metrics`, health.
- Extraction takes tens of seconds → async jobs with polling (alternatives recorded in an ADR).
- Spend guards: page cap, file-size cap, rate limit, result cache by document hash.
- **Exit:** API integration tests green; OpenAPI docs clean.

### M8 — Demo frontend

> Status: shipped as the live dashboard demo (precomputed sample contracts), with a headline KPI panel, a
> performance-by-field chart, the cost-vs-quality curve, a calibration view, and a per-contract explorer that
> compares each value to the expert label. The in-browser PDF highlight viewer below was not built.

- Upload a contract -> extracted fields, each linked to its **highlighted evidence in the PDF viewer**,
  with validation status/confidence shown.
- Results dashboard: per-field P/R, by-type rollup, parser cost-vs-F1, model comparison.
- Preloaded sample contracts, so the demo works instantly and costs nothing per visit.
- Stack chosen at the start of M8 (ADR).
- **Exit:** a new visitor understands the project in under 60 seconds.

### M9 — Deploy

> Status: deployed on Render as a Docker web service (free plan, auto-deploy on push). Because the demo serves
> precomputed output and makes no model calls, it needs no Secret Manager, spend guards, or GCS snapshots. Cloud Run
> was the original target; Render was chosen for a simpler free-tier fit.

- Docker (multi-stage), Cloud Run, Secret Manager for keys, GCS for DuckDB/results snapshots.
- Billing budget + alert; min-instances decision (cold start vs cost) in an ADR.
- Smoke test against the live URL in CI.
- **Exit:** public URL stable; cost per demo visit known.

### M10 — Write-up

> Status: complete. A recruiter-facing README, the full build journal, and private interview notes are done. A
> public blog post and a demo video remain optional follow-ups.

- README (problem, architecture diagram, results, limitations, how to run).
- Public blog post assembled from `BUILD_JOURNAL.md`.
- Short demo GIF/video as a fallback if the live demo is down.
- Interview notes: talking points, likely questions, honest limitations.

## Out of scope (for now)
- Auth/multi-tenancy, fine-tuning, human-in-the-loop review UI, non-contract document types.
