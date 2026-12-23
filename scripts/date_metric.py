#!/usr/bin/env python3
"""Re-score a stored run's date fields under the relative-forgiving lens (see docintel.eval.date_lens).

No model calls — it reads the predictions a run already wrote to DuckDB and re-scores the three date fields
two ways (strict vs relative-forgiving), then shows what that does to the headline macro-F1. This isolates
how much of the date-field "error" is the CUAD calendar-vs-relative-date gold artifact, not real mistakes.

    python scripts/date_metric.py                       # newest anthropic test run
    python scripts/date_metric.py --run <run_id>
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import duckdb  # noqa: E402

from docintel.config import load_settings  # noqa: E402
from docintel.data import load_contract_index, load_split  # noqa: E402
from docintel.eval import build_gold_set  # noqa: E402
from docintel.eval.date_lens import DateRow, date_field_result  # noqa: E402
from docintel.schema import TARGET_FIELDS, FieldType  # noqa: E402

_DATE_KEYS = [f.key for f in TARGET_FIELDS if f.field_type is FieldType.DATE]
_NAME = {f.key: f.name for f in TARGET_FIELDS}


def main() -> int:
    ap = argparse.ArgumentParser(description="Relative-forgiving date lens over a stored run.")
    ap.add_argument("--run", default=None, help="Run id (default: newest anthropic *test* run).")
    args = ap.parse_args()

    settings = load_settings()
    con = duckdb.connect(str(settings.db_path), read_only=True)

    run_id = (
        args.run
        or con.execute(
            "select run_id from runs where run_id like 'anthropic%test%' order by run_id desc limit 1"
        ).fetchone()[0]
    )
    split = con.execute("select split from runs where run_id = ?", [run_id]).fetchone()[0]
    print(f"Run: {run_id}  (split={split})\n")

    # Gold for the run's split, and the stored predictions for the date fields.
    ids = set(load_split(split))
    index = {r.contract_id: r for r in load_contract_index() if r.contract_id in ids}
    gold = build_gold_set(list(index.values()))
    preds = {
        (cid, fk): (bool(present), value)
        for cid, fk, present, value in con.execute(
            "select contract_id, field_key, present, value from predictions "
            "where run_id = ? and field_key in (select unnest(?))",
            [run_id, _DATE_KEYS],
        ).fetchall()
    }

    print("| date field | n | gold-abs | rel→abs | strict F1 | forg F1 | halluc s→f |")
    print("|---|--:|--:|--:|--:|--:|--:|")
    strict_f1s: list[float] = []
    forgiving_f1s: list[float] = []
    for key in _DATE_KEYS:
        rows: list[DateRow] = []
        for cid in index:
            g = gold[cid][key]
            p_present, p_value = preds.get((cid, key), (False, None))
            rows.append((g.present, g.raw_value, p_present, p_value))
        res = date_field_result(rows)
        strict_f1s.append(res.strict.f1)
        forgiving_f1s.append(res.forgiving.f1)
        print(
            f"| {_NAME[key]} | {res.n} | {res.gold_absent} | {res.relative_on_absent} | "
            f"{res.strict.f1:.3f} | {res.forgiving.f1:.3f} | "
            f"{res.strict.hallucination:.0%} → {res.forgiving.hallucination:.0%} |"
        )

    date_strict = sum(strict_f1s) / len(strict_f1s)
    date_forgiving = sum(forgiving_f1s) / len(forgiving_f1s)
    print(f"\nDate-type macro-F1:  strict {date_strict:.3f}  →  forgiving {date_forgiving:.3f}")

    # Headline impact: swap the 3 date fields' strict F1 for forgiving in the 16-field macro.
    all_f1 = dict(
        con.execute(
            "select field_key, f1 from scores where run_id = ? and field_key <> '__overall__'",
            [run_id],
        ).fetchall()
    )
    overall_strict = sum(all_f1.values()) / len(all_f1)
    swapped = dict(zip(_DATE_KEYS, forgiving_f1s, strict=True))
    overall_forgiving = sum(swapped.get(k, v) for k, v in all_f1.items()) / len(all_f1)
    print(
        f"Overall macro-F1 (16 fields):  strict {overall_strict:.3f}  →  "
        f"with forgiving dates {overall_forgiving:.3f}  (+{overall_forgiving - overall_strict:.3f})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
