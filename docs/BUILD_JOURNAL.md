# Build Journal — Document Intelligence Platform

A chronological record of how this project was built: what we did, what we decided, why, and what we learned.
Written as raw material for a public write-up. Newest entries at the bottom.

---

## Entry 1 — Kickoff and scoping (2026-12-21)

**What we're building.** A pipeline that takes commercial contracts in as PDFs and returns clean, validated JSON
records, evaluated against expert labels, deployed as a live demo.

**Dataset: CUAD** (Contract Understanding Atticus Dataset). 510 commercial contracts from SEC EDGAR, 41 clause
categories, ~13k annotations by lawyers, CC BY 4.0. Chosen because it has labels, so quality can be measured from day one
instead of judged by eye.

**Key observations before writing code**

1. *CUAD labels are spans, not values.* Gold annotations are highlighted text passages (reading-comprehension format),
   but our system outputs normalized values (`"governing_law": "Delaware"`). Bridging that gap — normalizers and
   per-type matching rules — is a core part of the evaluation design, not a detail.
2. *Precision means "no invented clauses."* Most clause categories are absent from most contracts. The costly error is
   claiming a clause that isn't there, so we'll report a hallucination rate on clause-absent contracts alongside P/R.
3. *CUAD PDFs are clean.* They're digitally generated, so a plain text-layer parser will do nearly perfectly and an
   OCR-vs-multimodal comparison would be uninformative. Decision: build a synthetic degraded ("scanned") subset so the
   parser study measures something real.
4. *Structured outputs guarantee shape, not truth.* Validation is layered: shape → semantics → grounding (the evidence
   quote must exist in the document) → one repair retry.
5. *Measure before building infrastructure.* First milestone with an LLM is a thin end-to-end slice on CUAD's own text
   files, scored on day one. Parsers, API, and deployment come after a baseline exists.

**Decisions made**

| Decision | Choice | Why |
|---|---|---|
| LLM provider | Pluggable: OpenAI and Anthropic behind one interface | Lets us compare quality/cost/latency instead of assuming; final choice made from harness data |
| Field types for reporting | entity, date, duration, categorical, clause-presence | Each needs a different matching rule; results break down along the same lines |
| Demo UX | Add a thin frontend with evidence highlighting | Recruiters won't use Swagger; grounding is the most convincing thing to show |
| Notes | This journal + ADRs + `results.md` | Every decision traceable; source for the public write-up |

**Next:** review and approve `BUILD_PLAN.md`, then M0 (repo foundations).

---

## Entry 2 — Design discussion: why compare Docling *and* LlamaParse? (2026-12-21)

The parsing study (M5) is not a beauty contest between two tools. Each parser stands for one strategy:

| Parser | Strategy it represents | Cost model | Trade-off |
|---|---|---|---|
| pypdf | Read the PDF's embedded text layer | ~free | The baseline. Fails completely on scans (no text layer) |
| Docling (IBM, open source) | **Build:** self-hosted layout model + OCR, runs on our own compute | Fixed compute, $0 per page | Data never leaves our machine and we control versions. Costs: heavy dependencies (PyTorch, model weights) → big container, slow CPU inference, cold starts |
| LlamaParse (LlamaIndex, hosted) | **Buy:** managed parsing API, with LLM/VLM-assisted modes | Pay per page | No infrastructure and strong on hard layouts. Costs: documents go to a third party, network latency, per-page spend, vendor dependency |
| Vision LLM on page images | **Skip parsing:** the model reads the pixels | Most expensive per page | Most robust to messy scans, but slowest and priciest; text is no longer an inspectable intermediate |

So the question the study answers is the real engineering question: *for this document type, at what quality level
does build beat buy, and when is "skip parsing" worth paying for?*

**What we expect, honestly.** Contracts are mostly prose, with few tables or complex layouts, so the layout
strengths of Docling and LlamaParse matter less here than they would for invoices or financial reports. On the clean
CUAD PDFs all three text parsers should land close to pypdf. The differences should show up on the degraded subset,
where OCR quality, reading order, and header/footer noise decide the result. If the expensive options don't beat the
cheap ones, that's a valid finding and we'll report it.

**Second-order criteria we'll also record:** whether the parser gives page numbers and bounding boxes (needed for
evidence highlighting in the demo UI), container size and cold start (Docling inside Cloud Run), and data-privacy
posture (relevant to real contract workloads).

**Consequence for the architecture:** all parsers sit behind one `Parser` interface and their outputs are cached by
(document hash, parser), so adding or removing a parser is cheap and parsing cost is paid only once per experiment.

---

## Entry 3 — Portfolio strategy: what *this* project is for (2026-12-21)

This project is not a one-off. It's **Project 1 of a planned 3–4 project portfolio** for a 2027 Applied AI Engineer
job search. The set, chosen for that target role:

1. **Doc Intelligence** (this one) — extraction + evaluation rigor.
2. **Enterprise Search / RAG** — the core retrieval skill, the most-asked topic in Applied-AI interviews.
3. **Multi-Step Agent** — the high-ceiling, differentiating capability.
4. **Working Backwards** — a bespoke build aimed at 2–3 specific target companies.

(Audio/conversation and self-hosted fine-tuning projects were deliberately deferred: heavier infra, and more
ML-Engineer than Applied-AI in flavor.)

**The honest risk we're designing around.** These projects come from a popular public list with a YouTube
following. Many candidates will build the exact same CUAD project with the exact same stack. The *idea* differentiates
nobody. So the investment goes where the differentiation actually is: honest per-field precision/recall, a
hallucination rate, a cost-vs-F1 parser curve, and real error analysis. The idea is commodity; the rigor is the moat.

**Decision — clean seams, not a speculative platform.** Every project in the portfolio shares a spine: an eval
harness, an LLM-provider abstraction, a DuckDB + tracing store, and a Docker/Cloud Run deploy pattern. The tempting
move is to build a grand shared "platform" on day one. We're explicitly **not** doing that — building an abstraction
before a second caller exists is speculative generality, and it usually fits the second use badly. Instead we build
Project 1 with those concerns behind clean module boundaries so they are *extractable*, and we extract the shared
platform only when Project 2 begins and shows what it genuinely needs (extract-on-second-use / rule of three). The
restraint is intentional and is itself an interview talking point about avoiding premature abstraction.

**Decision — keep Project 1 lean.** It's difficulty 1/5. Its jobs are: (a) ship clean, measured contract extraction;
(b) keep the reusable concerns cleanly separated; (c) land one memorable finding; then (d) stop. Polish budget is
reserved for the harder, more differentiating projects later in the portfolio.

**Plan amendments from this discussion:** added a "shippable at M4" principle (a tagged, standalone, resume-worthy
version before any parsing/infra work); added recording CUAD's published baselines to M1; set the headline we
optimize for — *"I can tell you my recall on Change-of-Control clauses, exactly why it trails Governing Law, and what
each point of accuracy costs."* Plan marked **v1 (approved direction)**.

**Next:** M0 — repository foundations.

---

## Entry 4 — M0: repository foundations (2026-12-21)

Built the skeleton everything else sits on. The goal of M0 isn't features — it's a foundation a reviewer recognizes
as production-grade on sight, and one the rest of the portfolio can reuse.

**Tooling chosen** (full reasoning in `docs/decisions/ADR-0001`):

- **uv** for Python version, virtualenv, dependency resolution and the lockfile — one fast tool instead of
  pip+venv+pip-tools. It fetched and pinned **Python 3.12** (deliberate: the later parsing stack — Docling, PyTorch,
  OCR wheels — has the broadest wheel coverage on 3.12, so pinning now avoids a migration later).
- **ruff** for both linting and formatting (replaces flake8 + black + isort + pyupgrade).
- **mypy in strict mode** — real type safety, and a clear rigor signal in the repo.
- **pytest + coverage**, **pre-commit** hooks, and a **GitHub Actions** workflow — all three run the *identical*
  `make check` gate (ruff lint + ruff format check + mypy + pytest), so there's no "works on my machine."
- **src/ layout** so the installed package is what gets tested, not the working directory.

**Result:** `make check` is green — ruff clean, format clean, mypy strict passes on all files, one smoke test
passing. Committed as the first commit on `main`.

**GitHub, deferred deliberately.** The plan was to create a private repo on the user's personal GitHub. On checking,
the machine's `gh` CLI was authenticated to what looks like a *work* account (an `easybee-ai` org login), not a
personal one. Pushing a personal job-search project to a company account is a mistake that's annoying to undo, so the
remote is on hold until the personal account is active in `gh`. The local git identity
(`Mohammed Ahnaf Tajwar <mohammedahnaf.tajwar@gmail.com>`) is correct, so commits are fine meanwhile. CI will light up
on the first push.

**M0 exit criterion met:** `make check` green locally. (Green in CI pending the first push.)

**Next:** point `gh` at the personal account and create the private repo; then M1 — download CUAD, explore it, choose
the target fields, and lock the splits.

### Update — GitHub set up, CI green (2026-12-21, same day)

Resolved the account question. The machine's `gh` had two logins: the work account (`...-easybee-ai`) and a personal
one (`ahnaf015`) that was simply inactive. Switched the active account to the personal one.

Handled commit attribution deliberately, because for a job-search repo the contribution graph matters. The local git
email didn't match the personal GitHub account, so commits wouldn't have linked to the profile. Rather than commit a
personal email into (eventually public) history, set the repo-local identity to GitHub's **`noreply`** address
(`199654175+ahnaf015@users.noreply.github.com`) — it attributes commits to the account without exposing a real email —
and rewrote the two unpushed commits to use it. Repo-local only, so commits in other repos are unaffected.

Created the private repo **`ahnaf015/document-intelligence-platform`** (kebab-case for a cleaner URL than the local
folder name) and pushed `main`. GitHub Actions ran the full gate on the first push and went **green in 14s** — install
uv, Python 3.12, deps, ruff lint, ruff format check, mypy strict, pytest all passing.

**M0 fully complete:** `make check` green locally *and* in CI. Private repo live.

**Next:** M1 — download CUAD, explore it (category frequencies, contract types, doc lengths), record published
baselines, choose the ~12–15 target fields, and lock the dev/test splits.

---

## Entry 5 — M1: data, exploration, and scoping (2026-12-21)

This is the first milestone with real substance. The goal: understand the data well enough to make — and defend —
the choices that everything downstream depends on.

### Getting the data reproducibly

CUAD v1 comes from Zenodo (the canonical source): 510 contracts, 41 clause categories, ~13k expert annotations,
CC BY 4.0, 106 MB. Rather than a manual download, I wrote `scripts/download_cuad.sh` — idempotent, checksum-verified
(md5 `c38f49…`), extracting into gitignored `data/`. A reviewer can reproduce the exact corpus with one command.

### What the EDA found (`docs/eda_report.md`, via `scripts/eda_cuad.py`)

1. **The positive-rate spread is ideal.** Clauses run from 100% (Parties, Document Name) down to 3% (Source Code
   Escrow). That full range is what lets us measure the *expensive* error — the model inventing a clause that isn't
   there — not just recall. This single fact shaped the whole field-selection strategy.
2. **Every contract fits one 128k-context call** (max ~84.5k est. tokens, p99 ~72k, **zero** over 128k). So
   full-context single-call extraction is viable corpus-wide on a modern model; chunk-vs-full-context becomes an
   *experiment* (M6) on the 47 contracts over 32k tokens, not a requirement. Token counts are a ~4-char/token
   estimate — to be confirmed with a real tokenizer in M3.
3. **CUAD is dirty in instructive ways.** On a raw filename compare, 12 of 510 contracts don't join to their text
   (trailing spaces, stray quotes like `.PDF'`, casing, an accented `É`); README and CSV disagree on a category name;
   one answer-column header is malformed (`- Answer`); PDF extensions are mixed-case. I built a normalization layer
   (`normalize_key`: Unicode-fold accents, strip extension-plus-junk, keep alphanumerics) that recovers **all 510**.
   This is exactly the "real data isn't clean" work that separates a rigorous project from a toy, and it's unit-tested.

### Scoping decisions (ADR-0002)

- **16 target fields** across all five types, spanning 100%→3% frequency. Deliberate picks: *Cap on Liability* +
  *Uncapped Liability* as semantic opposites (tests understanding, not keyword-matching); *Change of Control* (rare,
  subtle) vs *Governing Law* (common, easy) as the headline "strong-vs-weak" pair; and *Source Code Escrow* (3%) as a
  deliberate hallucination-stress field. The field registry (`src/docintel/schema/fields.py`) is the typed single
  source of truth: each field carries its type, CUAD column, description, difficulty, and corpus rate.
- **Splits: dev 50 / test 150 / pool 310.** Three-way so few-shot exemplars (later) never leak from dev or test.
  A deterministic 4000-seed search (`scripts/make_splits.py`) picks the split keeping every field's positive rate —
  and the document-length mix — closest to the corpus. Chosen seed 2825; worst-case test deviation **3.7%**, length
  buckets near-perfect. Manifests are committed JSON so the split is identical everywhere, including CI, even though
  the raw data is gitignored. On test we'll report **bootstrapped confidence intervals**, since rare fields have small
  support and the uncertainty must be shown, not hidden.

### Baselines recorded (`docs/cuad_baselines.md`)

The published CUAD numbers are fine-tuned **span extractors** scored on Jaccard overlap: best AUPR 48.2
(RoBERTa-large), best Precision@80%Recall 44.0 (DeBERTa-xlarge); no official leaderboard beats these. Crucially, the
paper does **not** benchmark the Yes/No answers, and our setup is different: a **zero-shot** LLM producing
**normalized values with grounding**. So these are context, not a target — I'll compare only where the tasks genuinely
line up, and flag the differences otherwise. (Noted a nuance for interviews: DeBERTa is "best" on precision-at-recall
but *not* on AUPR, where RoBERTa-large leads — "best" depends on the metric.)

### Engineering state

New typed, tested modules: `docintel.schema.fields` (registry), `docintel.data.cuad` (load + normalize + join),
`docintel.data.splits` (manifest loader). 22 tests pass (pure-function tests always run; data-dependent ones skip
when CUAD isn't present, so CI stays green without the dataset). `make check` green: ruff, mypy strict, pytest.

**M1 exit criteria met:** fields + splits committed; EDA findings recorded; baselines recorded; ADR-0002 written.

**Next:** M2 — turn CUAD's label spans into gold records and build the scorer (normalizers + per-type matchers +
precision/recall/F1 + hallucination rate), fully unit-tested, before any LLM is involved.

---

## Entry 6 — M2: gold records and the scorer (still no LLM) (2026-12-21)

This is the ruler. Everything downstream is measured with it, so it's built and tested against known answers
*before* any model is involved — if a number moves in M3, we want to trust the measurement, not debug it.

### Looking at the real answers first

Before writing a single normalizer I sampled the actual `-Answer` values, and the data immediately corrected two
assumptions:

1. **Warranty Duration isn't a duration.** Its answer column is pure Yes/No (435 No / 75 Yes) — CUAD labels only the
   *presence* of a warranty-duration clause, not the value. So I reclassified it as a clause-presence field. That
   leaves duration with Renewal Term (messy) and Notice Period (clean) — a nice easy/hard pair — and keeps 16 fields.
   Letting the data overrule the plan is the point of looking first.
2. **Values carry special tokens and noise.** Dates come as `m/d/yy` (2-digit years), but also `perpetual` and
   garbage `[]/[]/[]`; Renewal Term has `successive 1 year`, `perpetual`, even bare dates; Governing Law has 77
   variants including `People's Republic of China` and `Ontario, Canada`; Parties are `;`-separated with quoted
   aliases and non-breaking spaces.

### What got built (`docintel.eval`)

- **Normalizers** (`normalize.py`): dates → ISO (2-/4-digit years, day-first, month names, `perpetual`, rejecting
  partial `[]` gold); durations → days (1y=365, 1mo=30, ignoring "successive"); jurisdictions → canonical (strip
  "State of", fold punctuation, expand US abbreviations); parties → canonical name sets (aliases and corp suffixes
  removed).
- **Per-type matchers** (`matchers.py`): exact for dates/jurisdictions; **5% tolerance** for durations (so 12 months
  and 1 year agree, but 1 vs 2 years don't); **Jaccard ≥ 0.5** for entity name sets; plus **evidence overlap**
  (word-Jaccard of the cited quote vs the gold span) for grounding quality.
- **Gold builder** (`gold.py`): presence from the clause column for clause fields, from the answer column for value
  fields; evidence spans parsed from the stringified lists.
- **Scorer** (`scorer.py`): per-field precision/recall/F1 with the rule that a **wrong value counts as both a false
  positive and a false negative**; **hallucination rate** on gold-absent contracts; macro and micro rollups by type
  and overall; and **bootstrapped 95% confidence intervals** on F1 (resampling contracts), because several fields are
  rare and a bare point estimate would overstate certainty. Full methodology in ADR-0003.

### A real subtlety the oracle test caught

My first oracle run (feed gold back in as predictions — it must score 1.0) came back at ~0.9, not 1.0. The cause was
instructive: some gold values don't parse into their type (e.g. a bare date list stuffed in Renewal Term, or partial
dates like `[]/[]/2019`), so the type matcher rejected them even though prediction == gold. The fix is principled —
when the *gold* can't be parsed into its type, fall back to exact normalized-text equality, so a correct extraction is
never scored wrong just because we couldn't parse the label. After that, the oracle reads **exactly 1.0000 on the real
150-contract test split** (`scripts/run_oracle.py`), and normalizer coverage is ~91%+ of value gold parsing cleanly,
the rest being partial dates handled by the fallback.

### Tests

60 tests pass. The sanity checks that matter: oracle → 1.0 (synthetic *and* real gold), empty predictions → recall 0
/ F1 0, hallucination counted correctly, a wrong value registering as both FP and FN, and the bootstrap CI bracketing
the point estimate. `make check` green: ruff, mypy strict, pytest.

**M2 exit criteria met:** scorer fully unit-tested; oracle verified on real data; ADR-0003 on matching rules.

**Next:** M3 — the first end-to-end extraction: OpenAI and Anthropic behind one interface, Pydantic structured output
(value + evidence quote + page), one full-context call per contract on CUAD text, DuckDB for runs/predictions/scores,
response caching, Phoenix tracing — then the first real per-field P/R table.

---

## Entry 7 — M3: the extraction pipeline, built against a mock before any key (2026-12-21)

The goal of M3 is the first *real* per-field precision/recall table — OpenAI and Anthropic behind one interface,
structured output, cost tracking, a response cache, tracing. But I had no API keys yet, and I didn't want that to
block building the pipeline. So I built the whole thing provider-agnostic and drove it end-to-end with a **mock
provider**. When keys arrive, it's one flag (`--provider openai`) to real numbers — no code change.

### The seam: one provider interface, three implementations

Everything above the LLM layer speaks only `LLMResult` (parsed JSON + token usage + cost + latency). Below it sit
three providers that all satisfy one `LLMProvider` protocol:

- **OpenAI** — native Structured Outputs via `chat.completions.parse(response_format=<PydanticModel>)`.
- **Anthropic** — native structured output via `messages.parse(output_format=<PydanticModel>)`.
- **Mock** — calls no API; returns scripted answers. This is the reason the pipeline was buildable before keys.

The portability isn't a slide-deck claim: swapping providers really is a config flag, because nothing but the
`llm/` package imports a vendor SDK, and both SDKs are imported *lazily* so the mock and the whole test suite run
with an empty environment.

**A thing I learned wiring the real SDKs:** the current Anthropic SDK (2.x) has dropped the `temperature` knob in
favour of an `effort` setting, and exposes a proper `messages.parse` with `output_format` — the direct analog of
OpenAI's parse helper. So both providers are driven from the *same* Pydantic schema object. I only discovered this
by introspecting the installed SDK instead of trusting my memory of the old API; worth it, because the naive
`temperature=0` call would have failed at runtime.

### One schema, built from the field registry

The structured-output model (`ContractExtraction`) is **generated from `TARGET_FIELDS`**, not hand-written. Each of
the 16 fields becomes one `{present, value, evidence_quote, page}` object. That means the prompt, the JSON schema
both providers receive, and the scorer can never drift apart — there's a single source of truth. Every field is
*required but nullable*: the model must make an explicit present/absent decision for each one and cite a verbatim
quote whenever it claims presence. (`page` is carried from day one but stays null for CUAD text; it earns its keep
in M5 when real PDF parsers arrive.)

A deliberate non-obvious choice in the prompt: **the contract's filename is never shown to the model.** CUAD
filenames are often the contract's title, and the title is itself a target field (`document_name`) — showing it
would silently inflate that field's score. Small thing, easy to get wrong, exactly the kind of leak that makes a
benchmark lie.

### Cost and caching as first-class citizens

Every call records prompt/completion tokens, converts them to USD through a small price table, and measures latency.
A content-addressed **response cache** keys on (provider, model, temperature, max_tokens, system, user, schema) —
change any of them and you get a genuine fresh call; change nothing and you replay the exact bytes for free. Cache
hits are flagged and cost $0, so cost accounting stays honest across reruns.

### Everything lands in DuckDB

Four tables — `runs`, `llm_calls`, `predictions`, `scores`. The markdown table in `results.md` is for humans; the
database is the real artifact. The M3 results table is *generated from* `scores`, not hand-maintained, and I can ask
things like "worst fields by F1 across every run" or "what did the model predict for contract X?" in one SQL query.

### Proving it works with no keys

The `test_pipeline.py` end-to-end test is the one that matters: a **perfect** mock (gold fed back through the real
prompt → provider → schema → parse → scorer path) must score **exactly 1.0**, and an **empty** mock must score
recall 0. If either drifts, the plumbing is broken, not the model. Running the CLI for real:

- `--mock-mode perfect` on dev → macro-F1 **1.000** across all 16 fields. The pipeline is faithful end-to-end.
- `--mock-mode noisy` on the full 50-contract dev split → macro-F1 **0.833**, macro-P 0.958 > macro-R 0.767 (the
  injected noise drops some present fields), hallucination rate 0.3%. A realistic-shaped table, persisted and
  queryable, with cost/latency/cache columns all populated — produced without spending a cent.

`results.md` stays pristine: only **real-provider** runs write to it. Mock runs are pipeline checks — they print and
persist to the (gitignored) scratch DuckDB, but never pollute the reportable record.

### Tests & gate

82 tests pass (up from 60): the dynamic schema and its conversion, the mock provider and the protocol check, pricing,
the cache roundtrip and key-sensitivity, the prompt's no-leak guarantee, and the full mock→scorer→DuckDB path.
`make check` green: ruff, mypy strict (42 source files), pytest.

**M3 exit criteria (adapted to "before keys"):** provider abstraction with OpenAI + Anthropic + mock; one Pydantic
structured-output schema from the registry; single full-context call per contract; DuckDB persistence; response
cache; tracing scaffold (Phoenix, lazy, no-op fallback); and a per-field P/R table produced end-to-end on the mock.
The one thing that genuinely needs money — the *real* OpenAI-vs-Anthropic numbers — is the first thing to run the
moment keys are in `.env`.

**Next:** drop `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` into `.env`, run the dev split on a cheap model from each
provider, and land the first real per-field table + cost-vs-F1 comparison in `results.md`. Then M4: the validation
layers (evidence-quote grounding, type/enum checks) that turn raw extraction into *trustworthy* extraction.

---

## Entry 8 — M3: the first real numbers, and why the headline metric lied (2026-12-21)

Keys in `.env`, and the pipeline ran for real: **gpt-4o-mini, zero-shot, one full-context call per contract**,
the full 50-contract dev split. First result:

> **macro-F1 0.632** (95% CI 0.574–0.690) · macro-P 0.682 · macro-R 0.617 · mean hallucination **15.0%**
> cost **$0.13 total** ($0.0026/contract) · ~9s/contract · 2/50 served from cache (the smoke-test contracts —
> the cross-run cache works)

0.63 zero-shot across 16 deliberately-varied fields with the cheapest model is an honest, unflashy baseline.
The *shape* is the interesting part:

- **Clause-presence fields: high precision, lower recall, ~0% hallucination.** Audit Rights P1.00/R0.86,
  Cap on Liability P1.00/R0.77, Anti-Assignment P1.00/R0.74. When this model asserts a clause exists, it's
  almost always right; it just misses some. Conservative and trustworthy.
- **Date fields: the opposite** — high recall, but high "hallucination" (Effective Date 79%, Governing Law 38%,
  Agreement Date 33%). The model eagerly fills date fields in.
- **Parties F1 0.48** despite being in every contract — a surprise I'm flagging for error analysis (is it the
  model, or my strict name-set matcher?).

### The headline hallucination number was misleading — and finding that out is the whole point

15% sounds alarming. So I did what the metric exists to make possible: I pulled the actual predictions on the
contracts where gold says the field is *absent* but the model said *present*. For `effective_date` (the worst, 79%),
here's what the model actually "hallucinated":

- `value="upon execution"` — a real, relative effective date.
- `value="the date of last signing"`, evidence: *"effective as of the date of last signing (\"Effective Date\")"* —
  the model literally quoted the contract's defined Effective Date.

These aren't fabrications. The model is **correctly extracting relative/defined effective dates that CUAD's gold
doesn't record**, because CUAD's `-Answer` column only captures a concrete *calendar* date. So a large part of the
"hallucination" on date fields is a **gold-definition artifact**, not the model inventing facts.

That's the most valuable thing I learned today, and it cuts two ways:

1. **A raw metric can lie.** If I'd put "15% hallucination" in the README and stopped, I'd have been wrong about my
   own system. You have to read the errors. (The clause-presence hallucination rates — ~0–5% — *are* trustworthy,
   because "is this clause present" has no relative-vs-absolute ambiguity.)
2. **It sharpens M4.** The validation layer shouldn't just check "did the model cite a real quote" (it did here); it
   should distinguish *"present, but as a relative/forward reference"* from *"a concrete calendar date"*, and the
   results write-up needs an explicit CUAD-gold caveat for the date fields.

### What this run is and isn't

It's a real, reproducible baseline (config hash recorded, every prediction and score in DuckDB, table in
`results.md`). It is **not** the final number: it's one cheap model, zero-shot, no validation layer, and — as above —
the date metrics carry a known gold caveat. The job of M4–M6 is to move this honestly: add validation, add the
parser study, then a single locked test-set run at the end.

**Still pending:** the Anthropic half of the comparison (needs the key; code is ready). **Next:** M4 — validation
layers (evidence-quote grounding against the source text; type/enum checks; the relative-date distinction this run
surfaced), measured as an ablation against this 0.632 baseline.

---

## Entry 9 — M3: the other half of the comparison, and the first real cost/quality trade-off (2026-12-21)

Anthropic key in `.env`. Smoke run (2 contracts) passed end-to-end against the live API, then the full dev50 run:
**claude-haiku-5-5, zero-shot, one full-context call per contract.**

> **macro-F1 0.712** (95% CI 0.663–0.750) · macro-P 0.718 · macro-R 0.727 · mean hallucination **10.4%**
> cost **$1.30 total** ($0.0259/contract) · ~3.6s/contract · 2/50 from cache

### The headline is the trade-off, not the number

| Metric | gpt-4o-mini | claude-haiku-5-5 |
|---|--:|--:|
| macro-F1 | 0.632 (0.574–0.690) | 0.712 (0.663–0.750) |
| mean halluc. | 15.0% | 10.4% |
| cost / contract | $0.0026 | $0.0259 |

**+0.08 macro-F1 for ~10× the per-contract cost.** This is exactly the curve point the eval harness was built to
expose. The CIs overlap in the 0.663–0.690 band, so it's a real lean rather than a statistical knockout — I'll say
so honestly in the write-up. The interesting claim for M4: validation may let the cheaper model recover much of that
gap at a tenth of the spend, which would make "pay 10× for Haiku" the *wrong* call. That's a hypothesis to test, not
a conclusion.

### What the per-field table says (provider-independent signal)

- **Effective Date hallucination 64% on Haiku too.** The CUAD relative-vs-calendar-date gold artifact from Entry 8
  reappears across providers — confirming it's a gold-definition issue, not a model quirk. Good: it means my
  Entry-8 read generalizes.
- **Renewal Term F1 0.00 (support 16)** on Haiku — the sharpest failure in the run. Hallucination is only ~9%, so
  it's not inventing values; it's extracting the *wrong* form (almost certainly normalization: "1 year" vs
  "12 months", auto-renewal phrasing vs a term). Clearest M4 / error-analysis target, and a matcher-vs-model
  question like Parties was.
- **Parties jumped to F1 0.92** (vs 0.48 on gpt-4o-mini). The Entry-8 flag was at least partly model-specific, not
  purely my strict name-set matcher — though I still want to eyeball the matcher before trusting either number.
- **Expiration Date weak on both** (Haiku 0.41) — a genuinely hard field, not a provider artifact.

### Status

Both cheap-tier providers now have a real, reproducible dev50 baseline persisted in DuckDB with every prediction and
score, and both tables live in `results.md`. This closes the M3 comparison. **Next: M4 — validation layers**
(evidence-quote grounding, type/enum checks, the relative-date distinction), measured as an ablation against *both*
baselines, with Renewal Term normalization as the first concrete target.

---

## Entry 10 — M4 begins: the "0.00" field was the eval lying again (2026-12-21)

Opened M4 by doing the error analysis I'd flagged, not by writing validation code — I pulled the actual Renewal
Term predictions next to gold for the Haiku run (`present` rows only). The F1 0.00 made no sense next to a ~9%
hallucination rate: a model that isn't fabricating but scores zero is a *matching* failure, not an extraction one.
The pairs confirmed it instantly:

| CUAD gold | model predicted | truth |
|---|---|---|
| `successive 1 year` | `successive terms of one (1) year each` | same |
| `successive 2 years` | `successive two-year terms` | same |
| `3 years` | `three (3) years` | same |
| `successive 5 years` | `successive 5-year terms` | same |
| `succesive 1 year` *(gold typo)* | `successive 12-month periods` | same (12mo ≈ 1yr) |

The model was *right*. `normalize_duration` was wrong, in two concrete ways I could point at:

1. **No spelled-out cardinals.** `two-year` has no digit, so it returned `None` and fell through to strict text
   equality — an automatic miss against `2 years`.
2. **Punctuation glued the number to its unit.** The parser wanted `<number><space><unit>`, but real text writes
   `one (1) year` and `12-month` — a `)` or `-` sits between the digit and the unit, so even the digit-bearing
   cases failed to parse.

### The fix, and why it isn't cheating

Two changes to the single shared normalizer (`eval/normalize.py`), test-first: fold punctuation to spaces before
parsing, and map English cardinals (one…twenty, plus tens) to digits. Both are standard, pre-registerable text
normalizations — they don't look at *which* contract or *which* provider they help, so this isn't fitting the
matcher to the answer key. Because the matcher and (soon) the M4 output-validation layer both call this one
function, the fix lands in both places at once — the "normalized formats" half of M4 Layer 2, grounded in a real
failure instead of a guess.

### The honest before/after (re-scored from cache, $0 — no new API calls)

Every response was already in the content-addressed cache, so re-running only re-applied the scorer:

| | Renewal Term F1 | overall macro-F1 |
|---|--:|--:|
| claude-haiku-5-5 | **0.00 → 0.82** | 0.712 → **0.775** |
| gpt-4o-mini | 0.37 → **0.74** | 0.632 → **0.659** |

So the real cheap-tier gap is **0.775 vs 0.659** (Haiku +0.12), slightly *wider* than before the fix — the strict
matcher had been flattering gpt-4o-mini by zeroing both models equally on durations. And the fix is honest in the
other direction too: gpt-4o-mini's duration **hallucination stays at 22%** (vs Haiku's 7%) — a real quality gap the
blanket zero had hidden. The superseded 0.712/0.632 runs are pruned from `results.md` (they were an eval bug, not a
different experiment) but kept in DuckDB for provenance.

### Lesson (the recurring one)

This is the third time a scary-looking number turned out to be a measurement artifact (15% date "hallucination" in
Entry 8, then this). The pattern is becoming the project's thesis: **you cannot trust an aggregate metric you
haven't drilled into.** Every surprising cell in the table earns a look at the raw rows before it earns a conclusion.

**Next in M4:** Layer 3 (grounding) — require the evidence quote to fuzzy-match the source contract text, flag the
field when it doesn't; then Layer 4 (one repair retry on validation failure). Each measured as an ablation against
these corrected 0.775 / 0.659 baselines. ADR-0004 will record the validation strategy.

---

## Entry 11 — M4 Layer 3: grounding, and the safety net only the cheap model needed (2026-12-21)

Built the grounding layer: every *present* field cites a quote, and grounding asks the obvious question —
**is that quote actually in the contract?** No gold involved, so it's a signal we can act on in production, not
just on the eval split. `validate.grounding` scores a quote in [0,1]: a normalized substring match (the model
copied real text) is 1.0; otherwise token recall of the quote against the document, so an invented quote loses
points. Below 0.75 the field is "ungrounded." Three modes (`validate.Validator`): `off`, `flag` (report only),
`enforce` (drop an ungrounded positive to absent). It runs *after* the response cache, so the whole ablation cost
**$0** — not a single new API call.

### The finding: grounding is a model-dependent safety net

Ran `flag` first, just to look before acting:

- **claude-haiku-5-5: 0 of 418 present fields ungrounded.** Every citation Haiku gave is really in the document.
- **gpt-4o-mini: 11 of 404 ungrounded.** The cheaper model occasionally asserts a field behind a quote that
  isn't in the contract.

That alone is a result worth the whole layer: the grounding check is a *no-op* for the stronger model and catches
exactly the weaker model's phantom citations. It's a safety net Haiku doesn't need and gpt-4o-mini does.

### The ablation (gpt-4o-mini, dev50, off → enforce)

| metric | off (baseline) | enforce | Δ |
|---|--:|--:|--:|
| macro-precision | 0.705 | **0.735** | **+0.030** |
| macro-recall | 0.650 | 0.629 | −0.021 |
| macro-F1 | 0.659 | 0.650 | −0.009 |
| hallucination | 15.0% | 14.2% | −0.8pp |

Exactly the trade the layer is for: **drop ungrounded (probably-wrong) positives, buy precision, pay a little
recall.** Two value fields went to P=1.00 (Non-Compete, Warranty Duration). For a system where a confident wrong
answer costs more than a miss, that's the right direction.

### The honest wrinkle

Macro-F1 dipped slightly (−0.009), and drilling in (the habit is paying off) showed why: the recall loss was
concentrated in **clause-presence** fields, where the model sometimes backs a *correct* "yes" with a paraphrase
instead of a verbatim quote. Grounding reads the paraphrase as ungrounded and suppresses a right answer — a
grounding false-positive. So `enforce` is not a free win everywhere: it's clearly good on value fields, mixed on
clause-presence. The design conclusion (ADR-0004): keep `flag` as the safe default, scope `enforce` to value
fields, and let **Layer 4 (repair)** recover the rest by re-asking instead of dropping. That's the next build.

Shape of the code: new `docintel.validate` package (`grounding.py`, `validator.py`), wired optionally into the
`Extractor` (post-cache) and surfaced through a `--grounding {off,flag,enforce}` CLI flag with per-run grounding
stats in `results.md`. 95 tests, `make check` green. ADR-0004 records the strategy and the measured numbers.

---

## Entry 12 — M4 Layer 4: repair, and letting the model take back its own mistakes (2026-12-21)

Enforce was blunt: it dropped every ungrounded field, including the occasional correct-but-paraphrased one. Layer 4
does the careful version. When grounding flags a field, instead of dropping it we **re-ask the model about just
that field**, with the reason it was rejected ("your quote isn't in the contract — give a verbatim one or mark it
absent"). Then we re-ground the answer and resolve it three ways: *recovered* (new quote grounds — recall saved),
*flipped absent* (the model backs off — a clean self-correction), or *low-confidence* (still ungrounded, but we
**keep** it and flag it rather than silently dropping it). The repair call is targeted (only the failed fields,
batched per contract) and shares the response cache, so it's the only layer that spends tokens and only on the
handful that failed.

### The result: repair strictly beats enforce

gpt-4o-mini, dev50, its 11 ungrounded fields re-asked (2 contracts, so **2 repair calls**, ~$0.004):

| mode | macro-P | macro-R | macro-F1 | halluc. |
|---|--:|--:|--:|--:|
| off (baseline) | 0.705 | 0.650 | 0.659 | 15.0% |
| enforce | 0.735 | 0.629 | 0.650 | 14.2% |
| **repair** | **0.739** | **0.636** | **0.656** | 14.2% |

Challenged on its 11 phantom citations, the model **conceded 10** (flipped to absent) and **salvaged 1** with a
real quote. That's the whole story in one line: the grounding flag was a good lie-detector, and re-asking let the
model fix itself. Repair beats enforce on *all three* of precision/recall/F1 — it keeps enforce's precision gain
(+0.034 over baseline) and hallucination drop (−0.8 pp) but recovers the recall enforce threw away, landing macro-F1
within 0.003 of baseline. Precision for (almost) free. Haiku has nothing ungrounded, so repair is a no-op there —
as it should be.

### What I'm taking from M4 as a whole

The four layers tell one coherent story: **structure** (Pydantic) → **normalize** (durations/dates, Entry 10) →
**ground** (is the citation real?, Entry 11) → **repair** (let the model self-correct, here). And the recurring
lesson held the whole way: at every step the honest move was to *look at the rows* — the 0.00 that was a matcher
bug, the "hallucination" that was a gold artifact, the F1 dip that was paraphrased clause quotes. The validation
layers don't just raise a number; they make the system able to say "I'm not sure about this one," which is the
actual product.

Code: new `docintel.validate.repair` (`Repairer`, `RepairStats`), a repair prompt + a dynamic sub-schema over only
the failed fields, orchestrated in the `Extractor` and exposed as `--grounding repair`; `low_confidence` added to
`FieldPrediction`. The repair call is cost-accounted as a second billable call per contract. 100 tests, `make check`
green. **M4 is complete** — structure, semantics, grounding, repair, all measured as ablations. This is the
shippable, tag-able version the plan pointed at.

---

## Entry 13 — Tag, push, and a README that tells the real story (2026-12-21)

Cut the first release: annotated tag **`v0.1.0-m4`**, pushed with the branch to the private repo. Then the part
that actually matters for a portfolio — rewrote the top-level `README.md`, which had gone stale at M0
("early development… no API keys needed until M3"). The new one leads with what a hiring manager reads first: the
headline results table (Haiku 0.775 vs gpt-4o-mini 0.659 and the 10× cost gap), then the three "a metric lied"
findings, then the architecture diagram and the measured validation stack. Every number in it is lifted straight
from `results.md`, and I kept the caveats visible — dev-split only, test set still held out, not comparable to
CUAD's fine-tuned span baselines — because the credibility *is* the product here. Added the `LICENSE` the README
had been promising (MIT). The build plan stays as-is: it's the plan, and this journal is where progress lives.

With that, Project 1 stands on its own: a tagged repo a stranger can read top-to-bottom and understand both what it
does and why each decision was made. Next is M5 (the parsing cost/quality study) or Project 2 — but this one is
done enough to show.

---

## Entry 14 — M5: the parser study, where the obvious winner lost (2026-12-21)

The question M5 answers is the one every document-AI system faces: **which parser?** I built three behind one seam —
pypdf (text layer), Tesseract (OCR), and gpt-4o-mini (vision) — plus a seeded degradation harness that renders a
contract to images and adds skew/blur/low-DPI/noise, producing an *image-only* PDF (no text layer) to stand in for
a scan. Then I ran every parser on a clean and a degraded copy of the same 12 contracts, scoring parse quality
(character error rate vs CUAD's text) **separately** from the downstream extraction F1 it drives — and cost, and
latency. Vision calls and degraded PDFs are cached on disk, so the study reruns for free.

| parser | variant | CER | downstream F1 | $/doc | s/doc |
|---|---|--:|--:|--:|--:|
| pypdf | clean | 0.003 | 0.737 | $0 | 0.04 |
| pypdf | degraded | 1.000 | 0.188 | $0 | 0.00 |
| tesseract | clean | 0.013 | 0.532 | $0 | 6.4 |
| tesseract | degraded | 0.460 | 0.501 | $0 | 12.3 |
| vision (gpt-4o-mini) | clean | 0.311 | 0.615 | $0.024 | 20.8 |
| vision (gpt-4o-mini) | degraded | 0.294 | 0.489 | $0.024 | 33.6 |

### Three findings, and I verified the two surprising ones before believing them

**1. On a text layer, nothing beats reading it.** pypdf: CER 0.003, F1 0.737, free, 0.04 s. The degraded image-only
copy drops it to F1 0.188 — the text-layer cliff, exactly as designed. That part was expected.

**2. The surprise I had to chase: near-perfect OCR, much worse extraction.** Tesseract read clean pages at CER
0.013 — essentially perfect — yet downstream F1 was 0.532, a full 20 points below pypdf. That gap next to a 1.3%
error rate didn't add up, so I pulled the actual text. It *was* near-identical to pypdf's. The lesson isn't that
OCR failed; it's that **CER is the wrong yardstick**: a handful of OCR slips land in exactly the spans you extract —
a digit in a date, a character in a party name — and each one kills a field while barely moving the average. This
is the project's recurring thesis wearing a parser costume: *measure the thing you care about (downstream F1), not
the convenient proxy (CER).* It's the entire reason I scored them on separate axes.

**3. The bigger surprise: the "modern" multimodal parser was the worst — because it refused.** gpt-4o-mini's CER
was ~0.3 even on clean pages, which made no sense for a vision model until I read its output: *"I'm sorry, but I
can't assist with that."* I counted it — **the model refused to transcribe 32–36% of page images** (7 of 12 clean
docs, 5 of 12 degraded). Its one real virtue is stability (degraded CER ≈ clean CER, unlike the others), but a
third of pages coming back as a refusal, at $0.024/doc and 20–34 s/doc — the only paid parser and the slowest —
makes it unusable as a default here.

### The decision (ADR-0005)

Route by whether a usable text layer exists: **read the text layer (pypdf) when it's there; fall back to free OCR
(Tesseract) when it isn't.** On degraded docs OCR matches vision's F1 (0.501 vs 0.489) at zero dollars and half the
latency. The spec asked for an "OCR vs multimodal" verdict — here **OCR wins**, cleanly, and the cheap multimodal
model loses on cost, speed, *and* reliability. A good reminder that the newest tool isn't the default answer; the
measured one is. Vision keeps its seam (a stronger or refusal-hardened model might change the verdict) but isn't
routed to.

Caveats I kept visible: n=12 short contracts (F1 gaps are directional), synthetic degradation, and a vision result
specific to gpt-4o-mini at 150 DPI with a plain transcription prompt.

Code: `docintel.parse` (base seam, pypdf/tesseract/vision parsers, pypdfium2 renderer, seeded `degrade`, `quality`
CER via rapidfuzz, `study` harness with an on-disk parse cache) behind an optional `parse` extra; `scripts/
parse_study.py` emits the table, CSV, and chart. 112 tests (CI-safe + data/binary-gated), make check green.

---

## Entry 15 — The locked test set, touched once (2026-12-22)

From day one the rule was: iterate on dev, and touch the 150-contract test split exactly **once**, for the final
number, with the config already decided — so the test score can't be fished for. Today was that run. Config fixed
in advance: zero-shot, one full-context call per contract, `claude-haiku-5-5` as the headline (chosen on dev),
grounding in `flag` mode (reports ungrounded citations without changing the score). I did **not** re-ablate the
validation layers on test — that would spend the held-out set on analysis it isn't for.

| model | dev (50) | **test (150)** | Δ |
|---|--:|--:|--:|
| claude-haiku-5-5 | 0.775 | **0.741** (CI 0.694–0.770) | −0.034 |
| gpt-4o-mini | 0.659 | **0.654** (CI 0.609–0.685) | −0.005 |

**It generalized.** Haiku slipped 0.034 — within the overlapping CIs, and test150 is the larger, tighter sample,
so 0.741 is the number I trust. gpt-4o-mini barely moved (−0.005). The model gap held on held-out data (+0.087),
and so did the cost story ($0.026 vs $0.003 per contract). A small dev→test drop is the honest, expected shape:
dev was mildly optimistic, not overfit.

The result I'm happiest about isn't the F1 — it's the grounding. On dev, Haiku had **0 ungrounded citations out of
418**; I wondered if that was luck on a small sample. On test it was **0 out of 1234**. The claim "when this model
cites the contract, the quote is really there" now stands on 1234 held-out fields, not a lucky fifty. gpt-4o-mini
ran ~5% ungrounded (60/1202), consistent with dev — which is exactly why it's the model that needs the repair layer
and Haiku doesn't.

Per-field on test (Haiku), the shape from dev persisted: strong on Anti-Assignment (0.97), Audit Rights (0.90),
Governing Law and Agreement Date (0.86–0.87), Parties (0.85); weak on the rare clauses (Uncapped Liability 0.53,
Warranty Duration 0.60) and Expiration Date (0.59). The date "hallucination" stayed in the 34–53% range — still the
CUAD relative-vs-calendar-date gold artifact, not fabrication.

**The number to report:** macro-F1 **0.741** on 150 held-out CUAD contracts, zero-shot, cheap tier, with a
trustworthy ~7–9% clause-hallucination rate and zero ungrounded citations, at ~2.6¢/contract. That is the system's
performance, measured the way the whole project argued you have to: once, on data it never tuned against.

---

## Entry 16 — Can we make it better? The prompt experiment that said "you already did" (2026-12-22)

Looking at the per-field test numbers, the clearest *model* (not metric) weakness was recall on clause-presence:
Cap on Liability sat at P 0.98 / R 0.51 — the clause is there, the model misses half. And the cause was staring
back from our own system prompt: *"Prefer precision over recall: an unsupported answer is worse than admitting the
field is absent."* We told it to be conservative. So I added a **field-type-aware** variant (`--prompt balanced`):
keep the precision bias on *values*, but ask for thoroughness on *clause presence*, where missing a present clause
is the costly error. Hypothesis pre-registered: clause recall up, without blowing up clause hallucination.

Ran it on dev Haiku against the precision baseline (0.775):

| metric | precision | balanced | Δ |
|---|--:|--:|--:|
| macro-F1 | 0.775 | 0.766 | −0.009 |
| macro-P | 0.777 | 0.735 | −0.042 |
| macro-R | 0.793 | 0.830 | +0.037 |
| hallucination | 10.4% | 15.4% | +5.0 pp |
| clause-presence recall | 0.82 | 0.89 | +0.07 |
| clause-presence halluc | 8% | 14% | +6 pp |

**The hypothesis was confirmed mechanically and rejected as an improvement.** Recall jumped exactly where predicted
(Change of Control R 0.40 → 1.00, Uncapped Liability 0.62 → 0.92), but it bought that recall by giving back precision
and nearly doubling clause hallucination. Net macro-F1 was flat (−0.009, within noise). The prompt didn't find a
better point; it slid *along* the precision/recall frontier.

The sophisticated wrinkle: grounding still reported **0/451 ungrounded** on the balanced run. So the new errors are
**grounded hallucinations** — the model cites real contract text but misjudges whether it *constitutes* the clause
(it starts seeing Change-of-Control language everywhere; 35% hallucination on that field). **Layer-3 grounding is
structurally blind to this** — it checks that the quote exists, not that the clause call is right. A useful limit of
the grounding idea to know.

**Decision: keep `precision` as the default; retain `balanced` as a documented option.** For contract intelligence,
where a confident wrong answer costs more than a miss, the original operating point was already the right one — and
now I can prove it instead of asserting it. `balanced` stays for recall-sensitive uses (e.g. "surface every contract
that *might* contain a change-of-control clause for a human to review"), where catching everything matters more than
being right the first time. The experiment is reproducible via `--prompt {precision,balanced}` (it's in the config
hash), so the frontier is a knob, not a guess.

The honest answer to "can we make it better?": the single most promising lever turned out to confirm the design. The
real remaining gains are in the **ruler**, not the model — chiefly segmenting the date metric (much of Effective/
Expiration "error" is the known CUAD calendar-vs-relative-date gold artifact), which would raise the reported date
numbers *honestly* without trading anything. That's the next lever worth pulling.

---

## Entry 17 — Fixing the ruler: how much of the date "error" was never real (2026-12-22)

The prompt experiment said the model is fine; the remaining weakness was the *metric*. CUAD's date columns record
only concrete **calendar** dates, but contracts constantly define dates *relatively* ("upon execution", "the date
of last signing"), and the model extracts those correctly. The strict scorer counts a relative date on a
CUAD-blank contract as a hallucination. So I built a second lens (`docintel.eval.date_lens`): identical to the
scorer, except a *gold-absent* contract where the model's value doesn't parse as a calendar date is treated as out
of CUAD's scope — not credited, not penalized. Gold-present cases stay strict (a relative answer where a real
calendar date exists is still a miss). It re-scores the **stored** test150 predictions — no model calls, no
touching the held-out set, $0.

| date field | gold-absent | relative-on-absent | strict F1 → forgiving | halluc strict → forgiving |
|---|--:|--:|--:|--:|
| Agreement Date | 12 | 0 | 0.863 → 0.863 | 8% → 8% |
| Effective Date | 43 | 23 | 0.672 → 0.745 | **53% → 0%** |
| Expiration Date | 49 | 16 | 0.590 → 0.641 | 39% → 6% |

**Effective-date hallucination was 53% strict and 0% real.** Every one of the 23 "hallucinations" was a grounded
relative date CUAD's gold doesn't record. The model wasn't inventing dates — the gold is incomplete, exactly as
Entry 8 argued, now quantified on held-out data. Expiration Date is mostly the same artifact (39% → 6%, small real
residual). And the control worked: **Agreement Date didn't move at all** (0 relative-on-absent) — agreement dates
are written as calendar dates, so there's no artifact to forgive. That's the test that the lens is a principled
diagnostic and not just a knob that inflates numbers: it only touches the fields that actually have the problem.

The aggregate effect is deliberately honest and small — date-type macro-F1 0.708 → 0.750, overall macro-F1 0.741 →
**0.748** (+0.008, because dates are 3 of 16 fields). I'm *not* promoting 0.748 to the headline; 0.741 stays the
reported number under the locked methodology (ADR-0003). The value here isn't the +0.008 — it's that the scary part
of the story, the double-digit date "hallucination," is now shown to be a gold artifact rather than a trust problem,
with the number to prove it. That's the whole thesis one more time: when a metric looks alarming, the senior move is
to segment it until you know what it's actually measuring.

Code: `docintel.eval.date_lens` (pure, tested) + `scripts/date_metric.py` (re-scores any stored run from DuckDB).
121 tests, make check green.

---

## Entry 18 — The cost/quality curve, where the frontier model lost (2026-12-22)

We'd benchmarked only the cheap tier. To answer the question a hiring manager actually asks — *is it worth paying
more?* — I ran two step-ups on dev (gpt-4o-mini → gpt-4o, Haiku → claude-sonnet-5-6) and plotted F1 against
$/contract. Both model IDs smoke-tested first (names drift; gpt-4o priced, added `claude-sonnet-5-6` to the pricing
table). The four points:

| model | macro-F1 | clause-presence halluc | ungrounded | $/contract |
|---|--:|--:|--:|--:|
| gpt-4o-mini | 0.659 | 2.7% | 11/404 | $0.0026 |
| gpt-4o | 0.756 | 5.0% | 0/398 | $0.0443 |
| claude-haiku-5-5 | 0.775 | 8.1% | 0/418 | $0.0259 |
| claude-sonnet-5-6 | 0.831 | 8.8% | 0/450 | $0.0819 |

Three findings, and the first is the fun one:

**gpt-4o is Pareto-dominated by Haiku.** It scores *lower* (0.756 vs 0.775) at *higher* cost ($0.044 vs $0.026).
On the plot it sits down-and-to-the-right of Haiku — strictly worse on both axes. The "frontier" model is the wrong
choice here, and I'd never have known without measuring. A clean rebuttal to "just use the biggest model."

**The knee is Haiku.** It captures ~93% of Sonnet's F1 at a third of the cost, with clean grounding. That's the
model you ship. Sonnet is the real ceiling (0.831) but costs 3.2× Haiku for +0.056 F1 — a premium mode for
high-stakes extraction, not a default.

**Capability didn't buy trust in the naive way.** The scary overall hallucination numbers (Sonnet 15%) are mostly
the date-gold artifact — Sonnet's high recall finds more relative dates CUAD omits. On the clean clause-presence
signal, all four sit in a tight 2.7–8.8% band, with the cheaper, lower-recall models *slightly more conservative*.
And grounding was clean (0 ungrounded) for every model except the cheapest — stepping up from gpt-4o-mini is what
fixes its one real weakness (11/404 phantom citations).

**Recommendation:** ship Haiku (the knee); offer Sonnet as a premium high-accuracy mode; skip gpt-4o entirely. This
stayed on dev, so the reported 0.741 is untouched — promoting a new default would mean one clean validation on the
reserved `pool310`, never test150. Code: `scripts/model_curve.py` (reads baseline dev runs from DuckDB, draws the
curve). make check green.

That closes the "can we make it better?" arc: a model lever (prompt — confirmed the design), a ruler lever (date
lens — proved the artifact), and a ceiling lever (this curve — showed the knee and dethroned the frontier model).
The honest conclusion across all three: the system was already at a well-chosen operating point, and now I can say
exactly *why*, with the numbers to back each call.

---

## Entry 19 — Technique 1 of N: cross-field consistency checks (a real guardrail, a small lever)

Shifting from "raise F1" to "make the output trustworthy," the cheapest move is pure domain logic: some
combinations of extracted values are *impossible* regardless of how well each field grounds. `validate.consistency`
checks the unambiguous ones — an expiration date before the effective date, a renewal term of ≤0 or >100 years —
with no model call and no gold. A violation means at least one field is wrong.

Measured on the stored predictions (no re-run, $0):

- **test150 Haiku: 0 / 150 contracts violated** — and gpt-4o-mini test150 also 0. The model's extractions are
  internally consistent on the held-out set.
- **But on dev (50) every model fires 1–2 `expiration_before_effective`** — Haiku 1, gpt-4o 1, Sonnet 2. The check
  isn't dead; the test split just happens to be clean.

The one dev case is the point of the whole idea. Haiku extracted `effective_date = 1997-11-05` (correctly quoting
*"effective as of November 5, 1997"*) and `expiration_date = 1997-09-30`, citing *"until the termination date
specified in Exhibit A."* **Grounding passed** — that quote is really in the contract — but the extracted date is
*before* the effective date, which is impossible. So the consistency check caught a wrong value that grounding
structurally cannot: the quote is real, the value is nonsense in context.

**Verdict — does it meet the goal?** As a *trust guardrail*: yes. It catches a class of error (grounded-but-
impossible) nothing else in the stack can, for free, and the right action is to flag the implicated fields for
review — exactly the trust-first posture. As an *F1 lever*: no — ~1–2 per 50 contracts on dev, 0 on test, so it
doesn't move the headline. That's the honest shape of this technique: **cheap insurance, not a step change.** Keep
it as a validator a pipeline (or the future API) applies to each record; don't expect it to raise the number.
`docintel.validate.consistency` (pure, tested). 126 tests, make check green. Next technique: calibrated confidence
/ selective prediction — the one aimed squarely at the usefulness ceiling.

---

## Entry 20 — Technique 2 of N: self-reported confidence, and the usefulness ceiling moves

This is the one aimed at the real goal: not a higher average, but knowing *which* outputs to trust. I added a
per-field `confidence` to the extraction schema (the model reports a calibrated 0–1 probability that its answer is
right) and measured, over every present prediction on dev Haiku, whether confidence predicts correctness.

It does — and it's the first technique that changes what you can *ship*.

**Precision @ coverage** (425 present predictions; accept-all precision 0.779):

| precision target | auto-accept coverage |
|---|---|
| ≥ 90% | **73% of fields** |
| ≥ 85% | 88% of fields |
| ≥ 95% | ~1% (not reachable) |

The curve holds ~0.92–0.94 across 20–70% coverage, far above the 0.779 "trust everything" line. **Calibration** is
the striking part:

| confidence bin | n | mean conf | accuracy |
|---|--:|--:|--:|
| [0.0, 0.5) | 11 | 0.39 | 0.36 |
| [0.5, 0.7) | 39 | 0.57 | 0.21 |
| [0.7, 0.9) | 113 | 0.79 | 0.69 |
| [0.9, 1.0) | 262 | 0.93 | 0.92 |

The 0.9+ bucket is **62% of all predictions at 92% accuracy** against a stated 0.93 — nearly perfect calibration
exactly where a pipeline leans on it. The model genuinely knows when it's sure. The one blemish is textbook LLM
overconfidence in the **mushy middle** (0.5–0.7: says 0.57, is 21% right) — but that band is precisely what you'd
send to human review anyway, so it costs nothing.

**Verdict — does it meet the goal? Yes, decisively.** Where consistency (Entry 19) was a cheap guardrail, this
turns the average quality into a *selectable operating point*: **"auto-accept 73% of fields at 90% precision, route
the uncertain 27% to a human."** That is the difference between a demo metric and a shippable pipeline — and it's
free (one `confidence` field, no extra call). Confidence is now a first-class output; the scorer ignores it, so the
reported 0.741 is unaffected (it's the honest thing to carry anyway).

Caveat kept honest: measured on dev; a rigorous calibration number should be re-confirmed on held-out data (the
reserved `pool310`, or a fresh confidence-enabled run), since the test150 run predates this field. Code:
`confidence` on `ExtractedField`/`FieldPrediction` + the prompt, `scripts/confidence_curve.py` (precision@coverage +
reliability + chart). make check green.

Scorecard so far — consistency: guardrail (small). **confidence: ships the product (big).** Next candidates: a
verifier pass for grounded hallucinations, and retrieved few-shot from pool310.

---

## Entry 21 — Technique 3 of N: a verifier for grounded hallucinations (works, but blunt)

Grounding checks the quote exists; it can't check the quote *establishes* the clause. The verifier is a second,
cheap call that reads only the clause definition and the cited quote and judges "does this, on its own, establish
the clause?" — aimed squarely at the grounded-hallucination hole (real quote, wrong clause call) that the
balanced-prompt run exposed. Scoped to clause-presence fields, batched per contract, cached.

Run over the baseline Haiku dev clause predictions (108 TP, 22 grounded hallucinations):

| | value |
|---|--:|
| hallucinations caught | 11 / 22 (50%) |
| real clauses wrongly rejected | 16 / 108 (15%) |
| clause-presence precision | 0.831 → 0.893 (+0.062) |
| recall of kept clauses | 92 / 108 (0.852) |

**It works — grounding can't catch these, the verifier catches half of them.** But the quote-only critic is too
blunt to be a gate: of its 27 rejections only 11 were real hallucinations, so a "not established" verdict is wrong
59% of the time, and it throws away *more real clauses (16) than hallucinations it catches (11)*. As a hard suppress
it's the same bad trade as `enforce` — precision +0.06 for recall −0.15.

And some "catches" are not model errors at all. One rejected case was literally *'"Change in Control" means…'* — a
definition CUAD's gold marks absent. So the critic is re-surfacing the definition-vs-operative-clause ambiguity (a
cousin of the date gold artifact); quote-only judgment can't adjudicate it.

**Verdict — meets the goal as a *review flag*, not a *gate*.** The right home for it is Technique 2: a "not
established" verdict is an excellent **confidence reducer** — don't drop the field, lower its confidence and route
it to the human review bucket selective prediction already defines. That captures half the grounded hallucinations
at *zero* recall cost (nothing is auto-dropped). A full-contract critic would cut the false rejections but costs a
full call per field — not worth it over the flag-into-confidence path. Code: `docintel.validate.verifier` +
`scripts/verifier_eval.py` (+ mock-tested). 130 tests, make check green.

Scorecard: consistency = guardrail (small) · confidence = ships the product (big) · **verifier = a review signal,
best folded into confidence, not a standalone gate.** The pattern across all three: the levers that *trade* (enforce,
balanced prompt, verifier-as-gate) don't beat the operating point; the ones that make quality *actionable*
(confidence, and the verifier *as a flag into* confidence) are what move the use case.

---

## Entry 22 — Technique 4 of N: few-shot, and the result that proved me wrong

I expected few-shot to wash out — the model's already strong, the contracts are long, examples are expensive.
Built it anyway, the lean way: mine **one worked exemplar per field from the reserved `pool310` split** (a real
gold evidence span → its correct answer, ~900 tokens total) and prepend it to the prompt. Dev and test stay clean
because the examples come only from pool. Ran it on dev Haiku against the zero-shot baseline (0.775).

It didn't wash out. It was the biggest accuracy move of the whole arc:

| | zero-shot | few-shot | Δ |
|---|--:|--:|--:|
| macro-F1 | 0.775 | **0.838** | +0.063 |
| precision | 0.777 | 0.811 | +0.034 |
| recall | 0.793 | 0.881 | +0.088 |
| hallucination | 10.4% | 14.1% | +3.7 pp |
| $/contract | $0.026 | $0.028 | +~10% |

And the gains landed **exactly** on the fields I'd diagnosed as the real (non-artifact) weaknesses: **Cap on
Liability recall 0.58 → 0.77** (F1 0.71 → 0.85), Expiration Date 0.41 → 0.63, Governing Law 0.82 → 0.95, Warranty
recall 0.50 → 0.75, Renewal Term 0.82 → 0.91. Showing the model what each clause looks like fixed the under-recall.

### The part that reframes the cost/quality curve

In Entry 18 I concluded the accuracy ceiling was ~0.83, reachable only by paying for Sonnet. **That was wrong.**
Few-shot Haiku (0.838) **matches zero-shot Sonnet (0.831) at a third of the cost** ($0.028 vs $0.082/contract) — on
the cost/quality plot, few-shot Haiku Pareto-dominates the frontier model. The lever that broke the ceiling wasn't a
bigger model; it was a cheap model shown 16 examples. That is the most useful single lesson here: *before you pay
for scale, pay for context.*

### Honest about the trade

Not free and not pure. Hallucination rose (10.4 → 14.1%) — partly the date-gold artifact (more recall → more
relative dates CUAD omits), partly real over-eagerness: **Non-Compete regressed 0.83 → 0.71** as its precision fell
to 0.58. So it's a strong net-positive trade, not a free lunch; a more diverse exemplar set (the 16 came mostly from
one pool contract) or per-field tuning might trim the regressions. And 0.838 vs 0.831 is within dev-noise (±~0.04),
so the claim is "*reaches* Sonnet-level," not "beats."

### Status and the open decision

This is a **dev** ablation (examples from pool, scored on dev — a fair, uncontaminated measurement). To promote
0.838 to a *reported* number would require re-running the locked **test150** with few-shot — a second, deliberate
touch of the held-out set, which is a decision to make explicitly, not drift into. For now the reported system
number stays the zero-shot test150 **0.741**; few-shot is a validated dev result and a strong candidate for the
default config. Code: `docintel.extract.fewshot` (mine + render), `build_user_prompt(examples=...)` + an
`Extractor(fewshot_examples=...)` seam, `scripts/fewshot_eval.py`. 134 tests, make check green.

**Final scorecard (can we make it better?):** consistency = small guardrail · confidence = ships the product
(usefulness) · verifier = a review signal, fold into confidence · **few-shot = the accuracy win (cheap model →
frontier accuracy)**. Two levers actually mattered — few-shot for accuracy, confidence for usefulness — and between
them they answer the question: yes, and here is exactly how much, at what cost, with what caveats.

---

## Entry 23 — Few-shot meets the held-out set: the dev number was ~3× too good

Dev said few-shot lifted Haiku to 0.838 (+0.063). The honest thing to do with a claim that big is spend the one
remaining test touch on it, config frozen. So I ran **test150 with few-shot** (a deliberate, pre-registered second
and final touch of the locked set — validating one config, not iterating on test):

| | zero-shot test | few-shot test | Δ |
|---|--:|--:|--:|
| macro-F1 | 0.741 | 0.763 | **+0.022** |
| precision | 0.733 | 0.735 | +0.002 |
| recall | 0.768 | 0.809 | +0.041 |
| hallucination | 12.1% | 13.7% | +1.6 pp |
| ungrounded | 0/1234 | 1/1282 | ~0 |

**The gain generalized, but shrank from +0.063 (dev) to +0.022 (test)** — and the CIs overlap (0.69–0.77 vs
0.72–0.79), so it's a small, positive, not-decisive lift. That ~3× shrinkage is the whole reason the test set was
locked from day one: a dev ablation is a hypothesis, not a result.

The per-field view is the satisfying part — it separates real signal from dev noise exactly along the line of
*whether I could explain the gain*:

- **Generalized (diagnosable):** showing the model a liability clause fixes its under-recall. **Cap on Liability
  0.672 → 0.811 (recall 0.51 → 0.69); Uncapped Liability 0.531 → 0.648 (recall 0.57 → 0.77).** These were the exact
  fields I'd flagged as the real, non-artifact weaknesses, and the fix held on held-out data.
- **Didn't generalize (dev noise):** Expiration Date (dev +0.22 → test +0.01) and Governing Law (dev +0.13 → test
  +0.01). Gains I had no mechanism for, and they evaporated.
- **Regressed:** Change of Control and Non-Compete slipped a little (more eager, less precise).

**Verdict and decision.** Few-shot is a *real but marginal* held-out improvement (+0.022), concentrated and robust
on the liability clauses, bought with +1.6 pp hallucination and ~10% more tokens. I'm **not** promoting it to the
single reported headline — 0.741 (zero-shot) stays the primary number, with 0.763 (few-shot) reported beside it as
a measured, available config. Overclaiming 0.838 would have been exactly the sin this whole project argues against.
The honest capstone to "can we make it better?": **yes — a little on accuracy (few-shot, +0.022 held-out, real on
the fields it was designed for), and a lot on usefulness (confidence/selective prediction) — and I can show you the
dev-vs-test gap that keeps the first number honest.** The test set has now been touched twice, deliberately; that is
its budget spent. Code: `--fewshot` on `run_extraction.py` (mines pool310, folds into the config hash + run id).
134 tests, make check green.

---

## Entry 24 — Context engineering: a clause-vocabulary glossary, and why I scoped it

The brief has one requirement the pipeline only *half* answered: *"documents carry their own vocabulary ... you'll
need good context engineering skills."* I'd been leaning on the model's priors plus the one-line field descriptions.
So I built an explicit **per-field contract-vocabulary glossary** (`src/docintel/extract/glossary.py`): not a reword
of "what is this field," but *"what does this clause look like in the wild, and how do I tell it from its
neighbours"* — the synonyms it hides behind (`in no event shall ... exceed` for a liability cap) and the
disambiguations models conflate (notice-to-terminate-**renewal** vs. a general termination notice; uncapped
liability = the *carve-outs* to a cap, not a second cap; governing *law* vs. venue/forum). Wired as a clean on/off
block (`--glossary`) so its effect is an ablation, not an unfalsifiable "we improved the prompt." I measured it on
**gpt-4o-mini** — the weaker model, where the senior prior says domain context should matter most (a frontier model
with stronger priors will see less).

**First result: a wash (+0.003), and the wash was the interesting part.** The +0.003 overall hid two opposing
forces. The glossary *worked exactly where designed* — clause-presence recall, the fields where recognising an
indirectly-phrased clause with no matching heading is the whole problem:

- Uncapped Liability **+0.21 recall**, Anti-Assignment **+0.21 recall**, Non-Compete **+0.17**, Cap on Liability
  **+0.12 recall**, Warranty Duration +0.12. Hypothesis confirmed: domain vocabulary helps a weak model find
  clauses it was otherwise blind to.

…and *backfired on value fields*, where the extra instruction over-steered:

- **Effective Date −0.276 F1** — the worst. My note "extract the relative phrase verbatim when no calendar date is
  given" made the model *more* eager to emit relative dates, which CUAD gold marks absent → hallucination 93%. The
  glossary **amplified a gold artifact I already knew about** (Entry 8/17).
- Parties −0.10 (the "full legal names" note changed output form, penalised by the strict name-set matcher),
  Governing Law −0.09 ("don't report venue" cost real recall), Notice-to-terminate −0.15.

**The losses weren't random — they were my disambiguation notes over-constraining a weak model on fields where it
already knew the value shape.** This is the *same lesson as the balanced-prompt ablation (Entry 16)*: field-type
matters, and uniform treatment is wrong. So I scoped the glossary to **clause-presence fields only**
(`--glossary-scope clause`) and re-ran:

| gpt-4o-mini, dev50 | macro-F1 | macro-P | halluc. |
|---|--:|--:|--:|
| zero-shot baseline | 0.659 | 0.705 | ~15% |
| glossary, all fields | 0.662 | 0.723 | 20.8% |
| glossary, **clause only** | **0.695** | **0.769** | 16.2% |

**The wash became a +0.036 gain.** Scoping kept the clause-presence wins (Non-Compete +0.17, Warranty +0.14, Change
of Control +0.13, Anti-Assignment +0.10, Uncapped +0.05) and returned the value fields to baseline (Effective Date
−0.28 → −0.02, Governing Law back to 0.897, Parties −0.10 → +0.04). Precision rose to 0.769 and hallucination fell.
A couple of value fields still wobble ±0.04–0.06 from prompt cross-talk (any added text shifts the whole
generation) — honest dev noise at n=50.

**Verdict.** The glossary is a **real, cheap, generalizable recall lever — but only where recognition is the
bottleneck.** Context engineering isn't free: *more instruction is more steering, and steering cuts both ways.*
Apply domain vocabulary to clause-presence (where the model must recognise a clause it can't see), not to value
fields (where it already knows the shape and extra rules only over-constrain it). This **closes the brief's
"document vocabulary / context engineering" requirement as a measured, field-type-aware choice** — not "we told the
model about contracts," but "we measured which fields domain context helps, found it's clause recognition, scoped it
there, and can show the +0.036 and the value-field regression it avoids."

**Then I ran the frontier model to complete the matrix — and it sharpened the finding.** Full 2×3 on dev50:

| model | baseline | + glossary (all) | + glossary (clause) |
|---|--:|--:|--:|
| gpt-4o-mini (weak priors) | 0.659 | 0.662 (+0.003) | **0.695 (+0.036)** |
| claude-haiku-5-5 (frontier) | 0.775 | 0.770 (−0.005) | 0.779 (+0.004) |

On Haiku the scoped glossary is **+0.004 — within dev noise.** The recall lever still fires on the fields the weak
model needed (Uncapped +0.072 / recall 0.62→0.85, Warranty +0.099, Cap +0.030), but it's *cancelled* by the glossary
over-steering a model that didn't need it — most sharply **Non-Compete −0.256**: Haiku already recognised
non-compete, so the "exclusivity counts" nudge just made it over-call (recall stayed 1.0, precision collapsed). The
*same note* rescues the weak model and hurts the strong one. That is the cleanest statement of the result:
**domain-vocabulary context engineering is a weak-model lever — its value is inversely proportional to the model's
priors.** A frontier model already encodes standard contract vocabulary; telling it what it knows is, at best, noise
and, at worst, a push past judgment it already had right. **Measure, don't assume** — again. Recommendation:
scoped glossary for the cheap model, skip it for the frontier model. (A transient DNS failure killed the first Haiku
run mid-stream with no retry — a live reminder of the resilience gap: a one-call network blip shouldn't lose a whole
paid run. Re-ran and it completed.) Dev-only, no test-set touch (budget spent). Code:
`--glossary [--glossary-scope all|clause]`, folded into the config hash + run id. 139 tests, make check green.

**Five-technique scorecard (final):** #1 consistency = small guardrail · #2 confidence = ships the product (the big
usefulness win) · #3 verifier = review-flag, fold into confidence · #4 few-shot = accuracy win (+0.022 held-out) ·
**#5 glossary = clause-presence recall lever (+0.036 dev, when scoped by field type).** The through-line: levers
that *trade* (enforce, balanced prompt, verifier-as-gate, glossary-on-value-fields) don't beat the operating point;
levers that add real signal *where the bottleneck actually is* (few-shot on liability clauses, glossary on clause
presence, confidence everywhere) do.
