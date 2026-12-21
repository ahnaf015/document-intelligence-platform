"""Scorer tests: the sanity checks that make the ruler trustworthy.

Uses a small synthetic gold set (no CUAD data needed), plus one data-gated oracle check on real gold.
"""

import pytest

from docintel.data import default_cuad_dir
from docintel.eval import (
    ContractPrediction,
    FieldPrediction,
    GoldField,
    build_gold_set,
    oracle_predictions,
    score,
)
from docintel.eval.prediction import GoldSet

# Fields spanning several types; keys must exist in the registry.
_FIELDS = ("parties", "agreement_date", "governing_law", "change_of_control", "source_code_escrow")


def _gold_set() -> GoldSet:
    return {
        "c1": {
            "parties": GoldField(True, 'Acme Inc. ("Acme"); Beta LLC ("Beta")', ("Acme ... Beta",)),
            "agreement_date": GoldField(True, "5/8/14", ("dated May 8, 2014",)),
            "governing_law": GoldField(True, "Delaware", ("governed by Delaware law",)),
            "change_of_control": GoldField(True, None, ("upon a change of control",)),
            "source_code_escrow": GoldField(False, None, ()),
        },
        "c2": {
            "parties": GoldField(True, "Gamma Corp; Delta Co", ("Gamma ... Delta",)),
            "agreement_date": GoldField(True, "1/10/00", ("dated January 10, 2000",)),
            "governing_law": GoldField(False, None, ()),
            "change_of_control": GoldField(False, None, ()),
            "source_code_escrow": GoldField(False, None, ()),
        },
    }


def _score(preds: dict[str, ContractPrediction], gold: GoldSet, samples: int = 0):  # type: ignore[no-untyped-def]
    from docintel.schema import get_field

    fields = tuple(get_field(k) for k in _FIELDS)
    return score(preds, gold, fields=fields, bootstrap_samples=samples)


def test_oracle_scores_perfect() -> None:
    gold = _gold_set()
    report = _score(oracle_predictions(gold), gold)
    assert report.overall.macro_f1 == pytest.approx(1.0)
    for s in report.per_field.values():
        assert s.f1 == pytest.approx(1.0)
        assert s.precision == pytest.approx(1.0)
        assert s.recall == pytest.approx(1.0)


def test_empty_predictions_score_zero_recall() -> None:
    gold = _gold_set()
    empty = {cid: ContractPrediction(cid, {}) for cid in gold}
    report = _score(empty, gold)
    # Fields with gold positives must have recall 0 and F1 0.
    for key in ("parties", "agreement_date"):
        assert report.per_field[key].recall == pytest.approx(0.0)
        assert report.per_field[key].f1 == pytest.approx(0.0)
    # No false positives were produced -> no hallucinations.
    assert report.overall.mean_hallucination_rate == pytest.approx(0.0)


def test_hallucination_is_counted() -> None:
    gold = _gold_set()
    # Predict source_code_escrow present on both contracts, where gold is absent on both.
    preds = {
        cid: ContractPrediction(cid, {"source_code_escrow": FieldPrediction(present=True)}) for cid in gold
    }
    report = _score(preds, gold)
    sce = report.per_field["source_code_escrow"]
    assert sce.negatives == 2
    assert sce.fp == 2
    assert sce.hallucination_rate == pytest.approx(1.0)


def test_wrong_value_counts_as_fp_and_fn() -> None:
    gold = _gold_set()
    # Right presence, wrong date value on c1.
    preds = {
        "c1": ContractPrediction("c1", {"agreement_date": FieldPrediction(True, "1/1/2001")}),
        "c2": ContractPrediction("c2", {"agreement_date": FieldPrediction(True, "1/10/00")}),
    }
    report = _score(preds, gold)
    ad = report.per_field["agreement_date"]
    assert ad.tp == 1  # c2 correct
    assert ad.fp == 1 and ad.fn == 1  # c1 wrong value is both
    assert ad.precision == pytest.approx(0.5)
    assert ad.recall == pytest.approx(0.5)


def test_bootstrap_ci_brackets_point_estimate() -> None:
    gold = _gold_set()
    report = _score(oracle_predictions(gold), gold, samples=200)
    o = report.overall
    assert o.macro_f1_ci.lo <= o.macro_f1 <= o.macro_f1_ci.hi + 1e-9


_HAS_DATA = (default_cuad_dir() / "master_clauses.csv").exists()


@pytest.mark.skipif(not _HAS_DATA, reason="CUAD data not present")
def test_oracle_on_real_gold_is_perfect() -> None:
    from docintel.data import load_contract_index

    recs = load_contract_index()[:20]
    gold = build_gold_set(recs)
    report = score(oracle_predictions(gold), gold, bootstrap_samples=0)
    assert report.overall.macro_f1 == pytest.approx(1.0)
