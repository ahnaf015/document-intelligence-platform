#!/usr/bin/env python3
"""M5 parsing study: for each parser × {clean, degraded}, measure parse quality (CER), downstream
extraction F1, cost, and latency on a small subset of short contracts — then write a table and a chart.

Parse quality is scored *separately* from downstream F1 so a parsing failure (the text never arrived) is
visible apart from an extraction failure (the text arrived garbled). Vision calls and degraded PDFs are both
cached on disk, so the first run pays and every rerun is free.

    python scripts/parse_study.py --limit 10 --vision          # text + OCR(if installed) + vision
    python scripts/parse_study.py --limit 10 --no-vision        # skip the paid vision parser
"""

from __future__ import annotations

import argparse
import csv
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from docintel.config import load_settings  # noqa: E402
from docintel.data import load_contract_index, load_split  # noqa: E402
from docintel.eval import build_gold_set, score  # noqa: E402
from docintel.extract import Extractor, ResponseCache  # noqa: E402
from docintel.llm import build_provider  # noqa: E402
from docintel.parse import (  # noqa: E402
    PypdfParser,
    TesseractParser,
    char_error_rate,
    tesseract_available,
)
from docintel.parse.base import Parser  # noqa: E402
from docintel.parse.study import build_pdf_index, cached_parse, ensure_degraded  # noqa: E402
from docintel.parse.vision_parser import build_vision_parser  # noqa: E402

_DOCS = Path(__file__).resolve().parents[1] / "docs"


@dataclass(slots=True)
class Row:
    parser: str
    variant: str
    n: int
    mean_pages: float
    mean_cer: float
    downstream_f1: float
    parse_cost_usd: float  # total over the subset
    parse_cost_per_doc: float
    mean_latency_s: float


def _subset(limit: int) -> list:
    """The `limit` shortest dev contracts that have both a text reference and a resolvable PDF."""
    index = {r.contract_id: r for r in load_contract_index()}
    pdf_index = build_pdf_index()
    recs = [
        index[c]
        for c in load_split("dev")
        if index[c].has_text and index[c].key in pdf_index and index[c].char_len
    ]
    recs.sort(key=lambda r: r.char_len or 0)
    return recs[:limit]


def _parsers(args: argparse.Namespace, openai_key: str | None) -> list[Parser]:
    parsers: list[Parser] = [PypdfParser()]
    if tesseract_available():
        parsers.append(TesseractParser(dpi=args.ocr_dpi))
    else:
        print("NOTE: tesseract not found — skipping the OCR parser.", file=sys.stderr)
    if args.vision:
        parsers.append(
            build_vision_parser(
                model=args.vision_model,
                api_key=openai_key,
                dpi=args.vision_dpi,
                max_pages=args.max_pages,
            )
        )
    return parsers


def main() -> int:
    ap = argparse.ArgumentParser(description="M5 parsing study.")
    ap.add_argument("--limit", type=int, default=10, help="Number of (shortest) contracts.")
    ap.add_argument("--vision", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--vision-model", default="gpt-4o-mini")
    ap.add_argument("--vision-dpi", type=int, default=150)
    ap.add_argument("--ocr-dpi", type=int, default=300)
    ap.add_argument("--max-pages", type=int, default=None, help="Cap pages for vision/degraded (cost guard).")
    ap.add_argument("--downstream-model", default="gpt-4o-mini")
    args = ap.parse_args()

    settings = load_settings()
    subset = _subset(args.limit)
    if not subset:
        print("No contracts with both txt and pdf found — is CUAD downloaded?", file=sys.stderr)
        return 1
    gold = build_gold_set(subset)
    pdf_index = build_pdf_index()
    parsers = _parsers(args, settings.openai_api_key)

    provider = build_provider("openai", settings, model=args.downstream_model)
    extractor = Extractor(provider, cache=ResponseCache(settings.cache_dir))

    work_dir = settings.data_dir / "parse_work"
    parse_cache = settings.data_dir / "parse_cache"

    print(
        f"Subset: {len(subset)} contracts ({min(r.char_len for r in subset)}–"
        f"{max(r.char_len for r in subset)} chars). Parsers: {[p.name for p in parsers]}"
    )

    rows: list[Row] = []
    for parser in parsers:
        for variant in ("clean", "degraded"):
            cers: list[float] = []
            costs: list[float] = []
            lats: list[float] = []
            pages: list[int] = []
            preds: dict[str, object] = {}
            for rec in subset:
                src = pdf_index[rec.key]
                pdf = (
                    src
                    if variant == "clean"
                    else ensure_degraded(src, rec.contract_id, work_dir, max_pages=args.max_pages)
                )
                pr = cached_parse(parser, pdf, rec.contract_id, variant, parse_cache)
                ref = rec.txt_path.read_text(encoding="utf-8", errors="ignore")  # type: ignore[union-attr]
                cers.append(char_error_rate(pr.text, ref))
                costs.append(pr.cost_usd)
                lats.append(pr.latency_s)
                pages.append(pr.n_pages)
                preds[rec.contract_id] = extractor.extract(rec.contract_id, pr.text).prediction
            report = score(preds, {c: gold[c] for c in preds})  # type: ignore[arg-type]
            total_cost = sum(costs)
            rows.append(
                Row(
                    parser=parser.name,
                    variant=variant,
                    n=len(subset),
                    mean_pages=statistics.mean(pages),
                    mean_cer=statistics.mean(cers),
                    downstream_f1=report.overall.macro_f1,
                    parse_cost_usd=total_cost,
                    parse_cost_per_doc=total_cost / len(subset),
                    mean_latency_s=statistics.mean(lats),
                )
            )
            print(
                f"  {parser.name:14} {variant:8}  CER {rows[-1].mean_cer:.3f}  "
                f"F1 {rows[-1].downstream_f1:.3f}  ${rows[-1].parse_cost_per_doc:.4f}/doc  "
                f"{rows[-1].mean_latency_s:.2f}s/doc"
            )

    _write_outputs(rows, len(subset))
    return 0


def _write_outputs(rows: list[Row], n: int) -> None:
    csv_path = _DOCS / "parse_study.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            ["parser", "variant", "n", "mean_pages", "cer", "downstream_f1", "cost_per_doc", "latency_s"]
        )
        for r in rows:
            w.writerow(
                [
                    r.parser,
                    r.variant,
                    r.n,
                    f"{r.mean_pages:.1f}",
                    f"{r.mean_cer:.4f}",
                    f"{r.downstream_f1:.4f}",
                    f"{r.parse_cost_per_doc:.5f}",
                    f"{r.mean_latency_s:.3f}",
                ]
            )

    lines = [
        "| parser | variant | CER | downstream F1 | $/doc | s/doc |",
        "|---|---|--:|--:|--:|--:|",
    ]
    for r in rows:
        lines.append(
            f"| {r.parser} | {r.variant} | {r.mean_cer:.3f} | {r.downstream_f1:.3f} | "
            f"${r.parse_cost_per_doc:.4f} | {r.mean_latency_s:.2f} |"
        )
    (_DOCS / "parse_study.table.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    _chart(rows, n, _DOCS / "parse_study.png")
    print(f"\nWrote {csv_path.name}, parse_study.table.md, and parse_study.png to docs/.")


def _chart(rows: list[Row], n: int, out: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    parsers = sorted({r.parser for r in rows}, key=lambda p: (p != "pypdf", p))
    variants = ["clean", "degraded"]
    colors = {"clean": "#2b6cb0", "degraded": "#c05621"}  # calm blue, burnt orange
    by = {(r.parser, r.variant): r for r in rows}
    x = range(len(parsers))
    width = 0.38

    fig, (ax_f1, ax_cer) = plt.subplots(1, 2, figsize=(11, 4.2))
    for i, variant in enumerate(variants):
        offs = [xi + (i - 0.5) * width for xi in x]
        f1s = [by[(p, variant)].downstream_f1 if (p, variant) in by else 0 for p in parsers]
        cers = [by[(p, variant)].mean_cer if (p, variant) in by else 0 for p in parsers]
        ax_f1.bar(offs, f1s, width, label=variant, color=colors[variant])
        ax_cer.bar(offs, cers, width, label=variant, color=colors[variant])

    for ax, title, ylab in (
        (ax_f1, "Downstream extraction F1", "macro-F1"),
        (ax_cer, "Parse quality (lower is better)", "character error rate"),
    ):
        ax.set_xticks(list(x))
        ax.set_xticklabels(parsers)
        ax.set_title(title)
        ax.set_ylabel(ylab)
        ax.grid(axis="y", alpha=0.25)
        ax.set_axisbelow(True)
        ax.legend(title="document")
    fig.suptitle(f"Parser cost/quality on clean vs degraded contracts (n={n})", fontweight="bold")
    fig.tight_layout()
    fig.savefig(out, dpi=140)
    plt.close(fig)


if __name__ == "__main__":
    raise SystemExit(main())
