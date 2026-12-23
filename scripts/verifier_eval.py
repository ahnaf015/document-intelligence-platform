#!/usr/bin/env python3
"""Technique 3 — verifier pass: does auditing cited quotes catch grounded hallucinations?

Takes a stored run's PRESENT clause-presence predictions (field + cited quote) from DuckDB, asks the verifier
whether each quote actually establishes its clause, and scores the verdicts against gold:

- a present prediction with gold **absent** is a (grounded) hallucination — the verifier *should* reject it;
- a present prediction with gold **present** is correct — the verifier should *keep* it.

Reports the hallucination catch rate, the false-rejection rate, and the net precision/recall if we suppress
the rejected ones. The verifier makes new (cheap, cached) calls; the extraction is reused from the store.
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import duckdb  # noqa: E402

from docintel.config import load_settings  # noqa: E402
from docintel.data import load_contract_index, load_split  # noqa: E402
from docintel.eval import build_gold_set  # noqa: E402
from docintel.extract import ResponseCache  # noqa: E402
from docintel.llm import build_provider  # noqa: E402
from docintel.schema import TARGET_FIELDS, FieldType  # noqa: E402
from docintel.validate.verifier import Verifier, VerifyItem  # noqa: E402

_CLAUSE = {f.key: f for f in TARGET_FIELDS if f.field_type is FieldType.CLAUSE_PRESENCE}


def main() -> int:
    ap = argparse.ArgumentParser(description="Verifier eval over a stored run's clause predictions.")
    ap.add_argument("--run", required=True, help="run_id whose predictions to audit")
    ap.add_argument("--provider", default="anthropic")
    ap.add_argument("--model", default=None)
    args = ap.parse_args()

    settings = load_settings()
    con = duckdb.connect(str(settings.db_path), read_only=True)
    split = con.execute("select split from runs where run_id = ?", [args.run]).fetchone()[0]
    ids = set(load_split(split))
    index = {r.contract_id: r for r in load_contract_index() if r.contract_id in ids}
    gold = build_gold_set(list(index.values()))

    # present clause-presence predictions with a cited quote
    rows = con.execute(
        "select contract_id, field_key, evidence_quote from predictions "
        "where run_id = ? and present = true and field_key in (select unnest(?))",
        [args.run, list(_CLAUSE)],
    ).fetchall()
    by_contract: dict[str, list[VerifyItem]] = defaultdict(list)
    for cid, key, quote in rows:
        if quote:
            spec = _CLAUSE[key]
            by_contract[cid].append(VerifyItem(key, spec.name, spec.description, quote))

    provider = build_provider(args.provider, settings, model=args.model)
    verifier = Verifier(provider, cache=ResponseCache(settings.cache_dir))
    print(
        f"Auditing {sum(len(v) for v in by_contract.values())} present clause predictions "
        f"across {len(by_contract)} contracts with {provider.model}..."
    )

    tp = fp = tp_rejected = fp_caught = 0
    examples: list[str] = []
    for cid, items in by_contract.items():
        verdicts, _ = verifier.verify(cid, tuple(items))
        for it in items:
            gold_present = gold[cid][it.field_key].present
            established = verdicts.get(it.field_key, True)
            if gold_present:
                tp += 1
                if not established:
                    tp_rejected += 1
            else:
                fp += 1
                if not established:
                    fp_caught += 1
                    if len(examples) < 6:
                        examples.append(f"  CAUGHT {it.field_key} @ {cid[:28]}: {it.quote[:70]!r}")

    _report(tp, fp, tp_rejected, fp_caught, examples)
    return 0


def _report(tp: int, fp: int, tp_rejected: int, fp_caught: int, examples: list[str]) -> None:
    def pr(tp_: int, fp_: int) -> float:
        return tp_ / (tp_ + fp_) if (tp_ + fp_) else 1.0

    print(f"\npresent clause predictions: {tp + fp}  (TP {tp}, FP/hallucinations {fp})")
    print(f"hallucinations caught: {fp_caught}/{fp} ({fp_caught / fp:.0%})" if fp else "no FPs to catch")
    print(f"real clauses wrongly rejected: {tp_rejected}/{tp} ({tp_rejected / tp:.0%})" if tp else "")
    before = pr(tp, fp)
    after = pr(tp - tp_rejected, fp - fp_caught)
    kept = tp - tp_rejected
    print(f"\nclause-presence precision  before {before:.3f}  →  after suppress {after:.3f}")
    if tp:
        print(f"clause-presence recall kept: {kept}/{tp} = {kept / tp:.3f}")
    if examples:
        print("\nexamples of caught grounded hallucinations:")
        print("\n".join(examples))


if __name__ == "__main__":
    raise SystemExit(main())
