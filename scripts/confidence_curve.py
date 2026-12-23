#!/usr/bin/env python3
"""Technique 2 — selective prediction: is the model's self-reported confidence usable as a trust threshold?

Runs extraction on the dev split, then for every *present* field prediction records (confidence, correct?),
where correct = it would score as a true positive against gold. Two readouts:

- **precision @ coverage** — sort by confidence; at each coverage level (auto-accept the top-k most confident)
  report precision. If confidence is useful, precision is high at low coverage and decays.
- **reliability** — bucket by confidence, compare mean confidence to accuracy (are the 0.9s really 90%?).

The product question: can a consumer set a confidence threshold to auto-accept the easy fields and route only
the uncertain ones to a human — turning a 0.74 average into a high-precision, partial-coverage pipeline?
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from docintel.config import load_settings  # noqa: E402
from docintel.data import load_contract_index, load_split  # noqa: E402
from docintel.eval import build_gold_set  # noqa: E402
from docintel.eval.matchers import values_match  # noqa: E402
from docintel.extract import Extractor, ResponseCache  # noqa: E402
from docintel.llm import build_provider  # noqa: E402
from docintel.schema import TARGET_FIELDS, FieldType  # noqa: E402

_DOCS = Path(__file__).resolve().parents[1] / "docs"
_SPEC = {f.key: f for f in TARGET_FIELDS}


def main() -> int:
    ap = argparse.ArgumentParser(description="Confidence / selective-prediction curve.")
    ap.add_argument("--provider", default="anthropic")
    ap.add_argument("--model", default=None)
    ap.add_argument("--split", default="dev")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()

    settings = load_settings()
    ids = set(load_split(args.split))
    index = {r.contract_id: r for r in load_contract_index() if r.contract_id in ids and r.has_text}
    ordered = sorted(index)[: args.limit] if args.limit else sorted(index)
    gold = build_gold_set([index[c] for c in ordered])

    provider = build_provider(args.provider, settings, model=args.model)
    extractor = Extractor(provider, cache=ResponseCache(settings.cache_dir))
    print(f"Running {provider.model} on {len(ordered)} {args.split} contracts...")

    records: list[tuple[float, bool]] = []  # (confidence, correct)
    for cid in ordered:
        text = index[cid].txt_path.read_text(encoding="utf-8", errors="ignore")  # type: ignore[union-attr]
        pred = extractor.extract(cid, text).prediction
        for key, fp in pred.fields.items():
            if not fp.present:
                continue
            gf = gold[cid][key]
            spec = _SPEC[key]
            if spec.field_type is FieldType.CLAUSE_PRESENCE:
                correct = gf.present
            else:
                correct = gf.present and values_match(spec.field_type, gf.raw_value, fp.value)
            records.append((fp.confidence, bool(correct)))

    if not records:
        print("No present predictions.", file=sys.stderr)
        return 1
    _report(records)
    _chart(records, _DOCS / "confidence_curve.png")
    print(f"\nWrote {_DOCS / 'confidence_curve.png'}")
    return 0


def _report(records: list[tuple[float, bool]]) -> None:
    n = len(records)
    base = sum(ok for _, ok in records) / n
    uniq = sorted({c for c, _ in records})
    print(f"\n{n} present predictions · base precision (accept all) = {base:.3f}")
    print(f"distinct confidence values: {len(uniq)}  range [{uniq[0]:.2f}, {uniq[-1]:.2f}]")

    # precision @ coverage, sweeping the accept-above threshold
    ranked = sorted(records, key=lambda r: -r[0])
    print("\n| coverage | precision | conf threshold |")
    print("|--:|--:|--:|")
    correct = 0
    for i, (conf, ok) in enumerate(ranked, 1):
        correct += ok
        if i % max(1, n // 10) == 0 or i == n:
            print(f"| {i / n:.0%} | {correct / i:.3f} | ≥{conf:.2f} |")

    # best coverage at precision targets
    for target in (0.95, 0.90, 0.85):
        best = 0
        correct = 0
        for i, (_c, ok) in enumerate(ranked, 1):
            correct += ok
            if correct / i >= target:
                best = i
        print(f"precision ≥ {target:.0%}:  auto-accept up to {best / n:.0%} of fields")

    # reliability: bucketed mean-confidence vs accuracy
    print("\n| confidence bin | n | mean conf | accuracy |")
    print("|---|--:|--:|--:|")
    for lo, hi in ((0.0, 0.5), (0.5, 0.7), (0.7, 0.9), (0.9, 1.01)):
        bucket = [ok for c, ok in records if lo <= c < hi]
        if bucket:
            mc = sum(c for c, _ in records if lo <= c < hi) / len(bucket)
            acc = sum(bucket) / len(bucket)
            print(f"| [{lo:.1f}, {min(hi, 1.0):.1f}) | {len(bucket)} | {mc:.2f} | {acc:.2f} |")


def _chart(records: list[tuple[float, bool]], out: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ranked = sorted(records, key=lambda r: -r[0])
    n = len(ranked)
    cov, prec = [], []
    correct = 0
    for i, (_c, ok) in enumerate(ranked, 1):
        correct += ok
        cov.append(i / n)
        prec.append(correct / i)

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(cov, prec, color="#2b6cb0", linewidth=2)
    ax.axhline(prec[-1], color="#999", linestyle="--", linewidth=1, label=f"accept-all = {prec[-1]:.3f}")
    ax.set_xlabel("coverage (fraction of present fields auto-accepted, most-confident first)")
    ax.set_ylabel("precision of accepted fields")
    ax.set_title("Selective prediction: precision vs coverage (dev, Haiku)", fontweight="bold")
    ax.set_ylim(min(prec) - 0.02, 1.005)
    ax.grid(alpha=0.25)
    ax.set_axisbelow(True)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out, dpi=140)
    plt.close(fig)


if __name__ == "__main__":
    raise SystemExit(main())
