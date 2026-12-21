"""DuckDB persistence: every run, call, prediction, and score lands here.

Why a database and not just ``results.md``: the markdown table is for humans, but the real artifact is a
queryable record. With these four tables we can later ask "which fields regress between models?",
"what did GPT-4o-mini predict for contract X?", or "cost vs F1 across every run" in one SQL query — and
the M3 results table is itself generated *from* ``scores`` rather than hand-maintained.

Tables:
  runs         one row per evaluation run (provider, model, split, aggregate metrics, cost)
  llm_calls    one row per contract call (tokens, cost, latency, cache hit)
  predictions  one row per (run, contract, field) the model produced
  scores       one row per (run, field) plus an ``__overall__`` row, from the scorer
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType

import duckdb

from docintel.eval.prediction import ContractPrediction
from docintel.eval.scorer import ScoreReport
from docintel.extract.runner import CallRecord

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id              TEXT PRIMARY KEY,
    created_at          TIMESTAMP,
    provider            TEXT,
    model               TEXT,
    split               TEXT,
    n_contracts         INTEGER,
    temperature         DOUBLE,
    max_tokens          INTEGER,
    config_hash         TEXT,
    total_cost_usd      DOUBLE,
    total_latency_s     DOUBLE,
    n_cached            INTEGER,
    macro_precision     DOUBLE,
    macro_recall        DOUBLE,
    macro_f1            DOUBLE,
    hallucination_rate  DOUBLE,
    notes               TEXT
);
CREATE TABLE IF NOT EXISTS llm_calls (
    run_id              TEXT,
    contract_id         TEXT,
    provider            TEXT,
    model               TEXT,
    prompt_tokens       INTEGER,
    completion_tokens   INTEGER,
    cost_usd            DOUBLE,
    latency_s           DOUBLE,
    cached              BOOLEAN
);
CREATE TABLE IF NOT EXISTS predictions (
    run_id              TEXT,
    contract_id         TEXT,
    field_key           TEXT,
    present             BOOLEAN,
    value               TEXT,
    evidence_quote      TEXT
);
CREATE TABLE IF NOT EXISTS scores (
    run_id              TEXT,
    field_key           TEXT,
    field_name          TEXT,
    field_type          TEXT,
    n                   INTEGER,
    support             INTEGER,
    negatives           INTEGER,
    tp                  INTEGER,
    fp                  INTEGER,
    fn                  INTEGER,
    precision           DOUBLE,
    recall              DOUBLE,
    f1                  DOUBLE,
    f1_ci_low           DOUBLE,
    f1_ci_high          DOUBLE,
    hallucination_rate  DOUBLE,
    evidence_overlap    DOUBLE
);
"""


class Database:
    """A thin DuckDB wrapper that owns the schema and the four insert paths."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._con = duckdb.connect(str(path))
        self._con.execute(_SCHEMA)

    def __enter__(self) -> Database:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        self._con.close()

    def insert_run(
        self,
        run_id: str,
        provider: str,
        model: str,
        split: str,
        n_contracts: int,
        temperature: float,
        max_tokens: int,
        config_hash: str,
        total_cost_usd: float,
        total_latency_s: float,
        n_cached: int,
        report: ScoreReport,
        notes: str = "",
    ) -> None:
        o = report.overall
        self._con.execute(
            "INSERT OR REPLACE INTO runs VALUES "
            "($run_id,$created_at,$provider,$model,$split,$n,$temp,$maxtok,$cfg,"
            "$cost,$lat,$cached,$p,$r,$f1,$halluc,$notes)",
            {
                "run_id": run_id,
                "created_at": datetime.now(UTC),
                "provider": provider,
                "model": model,
                "split": split,
                "n": n_contracts,
                "temp": temperature,
                "maxtok": max_tokens,
                "cfg": config_hash,
                "cost": total_cost_usd,
                "lat": total_latency_s,
                "cached": n_cached,
                "p": o.macro_precision,
                "r": o.macro_recall,
                "f1": o.macro_f1,
                "halluc": o.mean_hallucination_rate,
                "notes": notes,
            },
        )

    def insert_calls(self, run_id: str, calls: list[CallRecord]) -> None:
        self._con.executemany(
            "INSERT INTO llm_calls VALUES (?,?,?,?,?,?,?,?,?)",
            [
                (
                    run_id,
                    c.contract_id,
                    c.provider,
                    c.model,
                    c.prompt_tokens,
                    c.completion_tokens,
                    c.cost_usd,
                    c.latency_s,
                    c.cached,
                )
                for c in calls
            ],
        )

    def insert_predictions(self, run_id: str, predictions: dict[str, ContractPrediction]) -> None:
        rows = [
            (run_id, cid, key, fp.present, fp.value, fp.evidence_quote)
            for cid, cp in predictions.items()
            for key, fp in cp.fields.items()
        ]
        if rows:
            self._con.executemany("INSERT INTO predictions VALUES (?,?,?,?,?,?)", rows)

    def insert_scores(self, run_id: str, report: ScoreReport) -> None:
        rows: list[tuple[object, ...]] = [
            (
                run_id,
                fs.key,
                fs.name,
                fs.field_type,
                fs.n,
                fs.support,
                fs.negatives,
                fs.tp,
                fs.fp,
                fs.fn,
                fs.precision,
                fs.recall,
                fs.f1,
                fs.f1_ci.lo,
                fs.f1_ci.hi,
                fs.hallucination_rate,
                fs.evidence_overlap,
            )
            for fs in report.per_field.values()
        ]
        o = report.overall
        rows.append(
            (
                run_id,
                "__overall__",
                "Overall (macro)",
                "overall",
                o.n_fields,
                None,  # support: not meaningful at the macro level
                None,  # negatives
                None,  # tp
                None,  # fp
                None,  # fn
                o.macro_precision,
                o.macro_recall,
                o.macro_f1,
                o.macro_f1_ci.lo,
                o.macro_f1_ci.hi,
                o.mean_hallucination_rate,
                None,  # evidence_overlap
            )
        )
        self._con.executemany("INSERT INTO scores VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
