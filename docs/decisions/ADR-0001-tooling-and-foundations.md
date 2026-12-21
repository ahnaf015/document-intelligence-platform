# ADR-0001 — Tooling and project foundations

- **Status:** accepted
- **Date:** 2026-12-21
- **Milestone:** M0

## Context

Before any feature work, the project needs a reproducible, strictly-checked foundation that a reviewer (or a hiring
manager reading the repo) immediately recognizes as production-grade, and that the rest of the portfolio can reuse.
The choices should favour speed, strictness, and clean module seams (see BUILD_PLAN principle 6), without pulling in
heavy dependencies this early.

## Options considered

1. **Dependency/packaging manager**
   - *pip + venv + requirements.txt* — universal, but no lockfile by default, slow, manual.
   - *Poetry* — mature, good lockfile; slower resolver, heavier.
   - **uv** — extremely fast, single tool for Python version + venv + lock + run, lockfile by default. Already
     installed on this machine. **Chosen.**

2. **Linter/formatter**
   - *flake8 + black + isort + pyupgrade* — several tools to wire together.
   - **ruff (lint + format)** — one fast tool replacing all of the above. **Chosen.**

3. **Type checking**
   - *none / loose* — faster to write, weaker signal.
   - **mypy in strict mode** — catches a class of bugs before runtime and signals rigor. **Chosen.**

4. **Python version**
   - *3.13* (system default) vs **3.12 (pinned)**. Pinned 3.12 because the later parsing stack (Docling, PyTorch,
     OCR wheels) and some LLM SDKs have the broadest, most battle-tested wheel coverage on 3.12. **Chosen: 3.12.**

5. **src layout vs flat** — **src/ layout** chosen: it prevents accidental imports of the working directory and is
   the packaging-correct default.

## Decision

uv (Python 3.12 pinned) · ruff (lint + format) · mypy strict · pytest + coverage · pre-commit mirroring CI ·
GitHub Actions running the exact `make check` gate · src/ layout · ADRs + a build journal for traceability.

## Consequences

- **Easier:** one `make check` gate runs locally, in pre-commit, and in CI — identical signal everywhere. Fast
  feedback (uv + ruff). Strict types catch mistakes early.
- **Cost accepted:** strict mypy adds friction when integrating untyped third-party libraries later (we'll add
  targeted `types-*` stubs or scoped ignores, documented where used). Pinning 3.12 means not using 3.13-only features.
- **Revisit when:** a core dependency drops 3.12 support, or strict mypy fights a library badly enough to warrant a
  per-module relaxation.

## Interview note

"I set up one quality gate — ruff, strict mypy, pytest — and ran the identical command locally, in pre-commit, and in
CI, so there's no 'works on my machine.' I pinned Python 3.12 deliberately for the ML/OCR wheel coverage I knew the
parsing stack would need later."
