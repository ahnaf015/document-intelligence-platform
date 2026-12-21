#!/usr/bin/env python3
"""Validate the scorer on real CUAD data, and measure normalizer coverage of the gold.

Run with:  uv run python -I scripts/run_oracle.py

Two things:
  1. Oracle check — feed gold back in as predictions; the scorer must read ~1.0 macro-F1 on real data.
     This is the M2 exit criterion ("oracle scores 1.0"), verified end-to-end, not just in unit tests.
  2. Normalizer coverage — for each value field, how many present-gold answers parse cleanly into their
     type vs fall back to exact-text matching. Honest view of how messy the gold is.
"""

from __future__ import annotations

from docintel.data import load_contract_index, load_split
from docintel.eval import build_gold_set, oracle_predictions, score
from docintel.eval import normalize as norm
from docintel.schema import TARGET_FIELDS, FieldType

_PARSERS = {
    FieldType.DATE: norm.normalize_date,
    FieldType.DURATION: norm.normalize_duration,
    FieldType.CATEGORICAL: norm.normalize_jurisdiction,
}


def main() -> int:
    test_ids = set(load_split("test"))
    records = [r for r in load_contract_index() if r.contract_id in test_ids]
    gold = build_gold_set(records)

    report = score(oracle_predictions(gold), gold, bootstrap_samples=0)
    print(
        f"Oracle macro-F1 on the {len(records)}-contract test split: {report.overall.macro_f1:.4f} "
        f"(expected 1.0000)\n"
    )

    print("Normalizer coverage of present gold (value fields):")
    print(f"  {'field':<32} {'present':>7} {'parsed':>7} {'fallback':>9}")
    for f in TARGET_FIELDS:
        parser = _PARSERS.get(f.field_type)
        if parser is None and f.field_type is not FieldType.ENTITY:
            continue
        present = parsed = 0
        for r in records:
            g = gold[r.contract_id][f.key]
            if not g.present:
                continue
            present += 1
            if f.field_type is FieldType.ENTITY:
                ok = bool(norm.normalize_entity_names(g.raw_value))
            else:
                ok = parser(g.raw_value) is not None  # type: ignore[misc]
            parsed += int(ok)
        if present:
            print(f"  {f.name:<32} {present:>7} {parsed:>7} {present - parsed:>9}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
