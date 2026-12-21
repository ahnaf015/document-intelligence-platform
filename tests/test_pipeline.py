"""End-to-end on the mock provider: extractor -> runner -> scorer -> DuckDB, no keys, no network.

This is the test that proves M3 is wired correctly: a 'perfect' mock (gold fed back through the real
prompt/provider/schema/parse path) must score exactly 1.0, and an 'empty' mock must score recall 0. If
either drifts, the plumbing — not the model — is broken.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from docintel.eval import score
from docintel.eval.prediction import GoldField, GoldSet
from docintel.extract import Extractor, run_split
from docintel.llm import MockProvider
from docintel.schema import TARGET_FIELDS, FieldType
from docintel.store import Database


def _full_gold(overrides: dict[str, GoldField]) -> dict[str, GoldField]:
    """All 16 fields, absent by default, with the given overrides."""
    g = {f.key: GoldField(present=False) for f in TARGET_FIELDS}
    g.update(overrides)
    return g


def _gold_set() -> GoldSet:
    return {
        "c1": _full_gold(
            {
                "parties": GoldField(True, "Acme Inc; Beta LLC", ("between Acme Inc and Beta LLC",)),
                "governing_law": GoldField(True, "California", ("laws of the State of California",)),
                "anti_assignment": GoldField(True, None, ("shall not assign",)),
            }
        ),
        "c2": _full_gold(
            {
                "parties": GoldField(True, "Gamma Corp; Delta Ltd", ("by Gamma Corp and Delta Ltd",)),
                "cap_on_liability": GoldField(True, None, ("liability shall not exceed",)),
            }
        ),
    }


def _field_dict(g: GoldField, ftype: FieldType) -> dict[str, Any]:
    if not g.present:
        return {"present": False, "value": None, "evidence_quote": None, "page": None}
    return {
        "present": True,
        "value": None if ftype is FieldType.CLAUSE_PRESENCE else g.raw_value,
        "evidence_quote": g.evidence_spans[0] if g.evidence_spans else None,
        "page": None,
    }


def _perfect_responder(gold_set: GoldSet, ordered_ids: list[str]) -> Any:
    answers = iter(
        {f.key: _field_dict(gold_set[cid][f.key], f.field_type) for f in TARGET_FIELDS} for cid in ordered_ids
    )

    def responder(system: str, user: str) -> dict[str, Any]:
        return next(answers)

    return responder


def test_perfect_mock_scores_one() -> None:
    gold = _gold_set()
    ids = sorted(gold)
    contracts = [(cid, f"TEXT OF {cid}") for cid in ids]
    provider = MockProvider(responder=_perfect_responder(gold, ids))
    run = run_split(Extractor(provider), contracts)
    report = score(run.predictions, gold)
    assert report.overall.macro_f1 == 1.0
    assert run.n_contracts == 2
    assert run.total_cost_usd == 0.0


def test_empty_mock_scores_zero_recall() -> None:
    gold = _gold_set()
    ids = sorted(gold)
    contracts = [(cid, f"TEXT OF {cid}") for cid in ids]
    run = run_split(Extractor(MockProvider()), contracts)  # default all_absent
    report = score(run.predictions, gold)
    # Fields with gold support now all miss -> their recall is 0.
    assert report.per_field["parties"].recall == 0.0
    assert report.per_field["parties"].support == 2


def test_persist_and_query_roundtrip(tmp_path: Path) -> None:
    gold = _gold_set()
    ids = sorted(gold)
    contracts = [(cid, f"TEXT OF {cid}") for cid in ids]
    run = run_split(Extractor(MockProvider(responder=_perfect_responder(gold, ids))), contracts)
    report = score(run.predictions, gold)

    db_path = tmp_path / "t.duckdb"
    with Database(db_path) as db:
        db.insert_run(
            run_id="r1",
            provider="mock",
            model="mock",
            split="dev",
            n_contracts=run.n_contracts,
            temperature=0.0,
            max_tokens=0,
            config_hash="abc",
            total_cost_usd=run.total_cost_usd,
            total_latency_s=run.total_latency_s,
            n_cached=run.n_cached,
            report=report,
            notes="test",
        )
        db.insert_calls("r1", run.calls)
        db.insert_predictions("r1", run.predictions)
        db.insert_scores("r1", report)

        import duckdb

        con = duckdb.connect(str(db_path))

        def scalar(sql: str) -> object:
            row = con.execute(sql).fetchone()
            assert row is not None
            return row[0]

        assert scalar("SELECT count(*) FROM runs") == 1
        assert scalar("SELECT count(*) FROM llm_calls") == 2
        # 2 contracts x 16 fields.
        assert scalar("SELECT count(*) FROM predictions") == 32
        # 16 field rows + 1 overall.
        assert scalar("SELECT count(*) FROM scores") == 17
        assert scalar("SELECT macro_f1 FROM runs WHERE run_id='r1'") == 1.0
        con.close()
