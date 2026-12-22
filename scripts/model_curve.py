#!/usr/bin/env python3
"""Plot the model cost/quality curve: macro-F1 vs $/contract across models, from stored dev runs.

Reads the baseline dev run (grounding off/flag, default prompt) for each model from DuckDB — no model
calls — and draws F1 against cost on a log-x axis, so the knee of the curve is visible. Writes
docs/model_curve.png and prints the table.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import duckdb  # noqa: E402

from docintel.config import load_settings  # noqa: E402

_DOCS = Path(__file__).resolve().parents[1] / "docs"


def main() -> int:
    con = duckdb.connect(str(load_settings().db_path), read_only=True)
    # One baseline point per model: the MOST RECENT dev run that isn't a validation/prompt variant,
    # so we reflect the current scorer/matcher (older pre-fix runs stay in DuckDB for provenance).
    rows = con.execute(
        """
        with base as (
            select r.model, r.provider, r.total_cost_usd / r.n_contracts as cost, s.f1, s.hallucination_rate,
                   row_number() over (partition by r.model order by r.run_id desc) as rk
            from runs r join scores s on r.run_id = s.run_id and s.field_key = '__overall__'
            where r.split = 'dev' and r.provider <> 'mock'
              and r.run_id not like '%enforce%' and r.run_id not like '%repair%'
              and r.run_id not like '%balanced%'
        )
        select model, provider, cost, f1, hallucination_rate from base where rk = 1 order by cost
        """
    ).fetchall()

    print(f"{'model':22}{'provider':11}{'F1':>7}{'halluc':>9}{'$/contract':>12}")
    for model, provider, cost, f1, halluc in rows:
        print(f"{model:22}{provider:11}{f1:7.3f}{halluc:9.1%}{cost:12.4f}")

    _chart(rows, _DOCS / "model_curve.png")
    print(f"\nWrote {(_DOCS / 'model_curve.png')}")
    return 0


def _chart(rows: list[tuple], out: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = {"openai": "#10a37f", "anthropic": "#d97757"}  # provider-ish hues, color-blind distinct
    fig, ax = plt.subplots(figsize=(8.5, 5.2))
    for model, provider, cost, f1, _halluc in rows:
        ax.scatter(cost, f1, s=120, color=colors.get(provider, "#666"), zorder=3, edgecolor="white")
        ax.annotate(
            f"{model}\nF1 {f1:.3f} · ${cost:.3f}",
            (cost, f1),
            textcoords="offset points",
            xytext=(10, -4),
            fontsize=9,
        )
    ax.set_xscale("log")
    ax.set_xlabel("cost per contract (USD, log scale)")
    ax.set_ylabel("macro-F1 (dev, zero-shot)")
    ax.set_title("Model cost / quality curve — the knee is Haiku", fontweight="bold")
    ax.grid(True, which="both", alpha=0.25)
    ax.set_axisbelow(True)
    handles = [
        plt.Line2D([], [], marker="o", linestyle="", color=c, label=p) for p, c in colors.items()
    ]
    ax.legend(handles=handles, title="provider")
    fig.tight_layout()
    fig.savefig(out, dpi=140)
    plt.close(fig)


if __name__ == "__main__":
    raise SystemExit(main())
