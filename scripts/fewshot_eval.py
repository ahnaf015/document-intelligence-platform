#!/usr/bin/env python3
"""Technique 4 — few-shot: does showing one mined example per field (from pool310) beat zero-shot?

Mines one worked exemplar per field from the reserved pool split, prepends them to the prompt, and runs the
dev split — then prints the per-field table vs the zero-shot baseline. Keeps dev/test clean (examples come
only from pool310). The point of interest is recall on the hard clauses the model under-recalled zero-shot.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from docintel.config import load_settings  # noqa: E402
from docintel.data import load_contract_index, load_split  # noqa: E402
from docintel.eval import build_gold_set, score  # noqa: E402
from docintel.extract import Extractor, ResponseCache, run_split  # noqa: E402
from docintel.extract.fewshot import build_examples_block, mine_exemplars  # noqa: E402
from docintel.llm import build_provider  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="Few-shot (pool310-mined) vs zero-shot on dev.")
    ap.add_argument("--provider", default="anthropic")
    ap.add_argument("--model", default=None)
    ap.add_argument("--split", default="dev")
    args = ap.parse_args()

    settings = load_settings()
    index = {r.contract_id: r for r in load_contract_index()}

    pool = [index[c] for c in load_split("pool") if c in index and index[c].has_text]
    exemplars = mine_exemplars(pool)
    block = build_examples_block(exemplars)
    print(
        f"Mined {len(exemplars)} exemplars from {len(pool)} pool contracts "
        f"(~{len(block)} chars added to each prompt)."
    )

    ids = [c for c in load_split(args.split) if c in index and index[c].has_text]
    gold = build_gold_set([index[c] for c in ids])
    contracts = [(c, index[c].txt_path.read_text(encoding="utf-8", errors="ignore")) for c in ids]  # type: ignore[union-attr]

    provider = build_provider(args.provider, settings, model=args.model)
    extractor = Extractor(provider, cache=ResponseCache(settings.cache_dir), fewshot_examples=block)
    print(f"Running few-shot {provider.model} on {len(contracts)} {args.split} contracts...")
    run = run_split(extractor, contracts)
    report = score(run.predictions, gold)

    o = report.overall
    print(
        f"\nFEW-SHOT  macro-F1 {o.macro_f1:.3f}  P {o.macro_precision:.3f}  R {o.macro_recall:.3f}  "
        f"halluc {o.mean_hallucination_rate:.1%}  cost ${run.total_cost_usd:.3f}"
    )
    print("\n(compare to the zero-shot baseline in docs/results.md)\n")
    print("| field | type | support | P | R | F1 |")
    print("|---|---|--:|--:|--:|--:|")
    for fs in report.per_field.values():
        print(
            f"| {fs.name} | {fs.field_type} | {fs.support} | {fs.precision:.2f} | "
            f"{fs.recall:.2f} | {fs.f1:.2f} |"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
