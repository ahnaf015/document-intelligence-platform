# Document Intelligence Platform

Turns messy commercial contracts (PDF) into **validated, grounded JSON records**, and measures the result against
[CUAD](https://www.atticusprojectai.org/cuad)'s expert labels — reporting per-field precision/recall, a hallucination
rate, and the cost of each point of accuracy.

> **Status:** early development (M0 — foundations). See [`docs/BUILD_PLAN.md`](docs/BUILD_PLAN.md) for the roadmap and
> [`docs/BUILD_JOURNAL.md`](docs/BUILD_JOURNAL.md) for the running build log.

## Why this exists

Document extraction is one of the most common real-world LLM workflows. Anyone can call a model and get JSON back; the
hard, interesting part is knowing **how good it is, where it fails, and what it costs** — and being able to prove it.
This project is built eval-first: the scorer exists before the model does.

## What it will demonstrate

- Per-field **precision/recall**, broken down by field type (entity · date · duration · categorical · clause-presence).
- A **hallucination rate** on contracts where a clause is genuinely absent.
- A **cost-vs-quality** comparison across parsers (text-layer, self-hosted OCR, hosted API, vision LLM) on both clean
  and synthetically-degraded ("scanned") documents.
- Layered **schema validation**: structured outputs → semantic rules → grounding (every value must quote the source)
  → a repair retry.

## Development

```bash
make setup    # create the venv (uv) and install dev deps + pre-commit hooks
make check    # the full gate: ruff lint + ruff format check + mypy strict + pytest
make help     # list all targets
```

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12 (uv will fetch it). No API keys are needed until M3.

## Project layout

See [`docs/BUILD_PLAN.md`](docs/BUILD_PLAN.md) for the target structure and milestone plan. Design decisions are
recorded as ADRs in [`docs/decisions/`](docs/decisions/).

## License

Code: MIT. CUAD data is CC BY 4.0 and is **not** committed to this repo (re-downloadable; see `scripts/`).
