#!/usr/bin/env python3
"""Precompute the demo's data files → ``demo/data/{dashboard,samples}.json``.

The live demo serves these static files: **no API key, no cost, no abuse surface.** They are the real
pipeline's output (same ``Extractor``, grounding + confidence) plus the eval numbers, frozen. Because the
dev responses are already in the on-disk cache, extraction runs for $0 (all cache hits).

    uv run python demo/precompute.py                 # auto-pick ~5 readable dev contracts
    uv run python demo/precompute.py <id> <id> ...    # explicit contract ids
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import duckdb  # noqa: E402

from docintel.config import load_settings  # noqa: E402
from docintel.data import load_contract_index, load_split  # noqa: E402
from docintel.eval import build_gold_set  # noqa: E402
from docintel.eval.matchers import values_match  # noqa: E402
from docintel.extract import Extractor, ResponseCache  # noqa: E402
from docintel.llm import build_provider  # noqa: E402
from docintel.schema import TARGET_FIELDS, FieldType  # noqa: E402
from docintel.validate import GroundingMode, Validator  # noqa: E402

_DATA = Path(__file__).resolve().parent / "data"
_MODEL = "claude-haiku-5-5"
_MIN_CHARS, _MAX_CHARS = 8_000, 45_000
_N_SAMPLES = 5

# Headline / held-out run, and the four dev runs behind the cost/quality curve.
_HEADLINE_RUN = "anthropic-claude-haiku-5-5-test-g-flag-20261222-015122"
_FEWSHOT_RUN = "anthropic-claude-haiku-5-5-test-g-flag-fewshot-20261223-011125"
_CURVE_RUNS = [
    ("openai-gpt-4o-mini-dev-20261221-215041", "gpt-4o-mini", False),
    ("openai-gpt-4o-dev-g-flag-20261222-154307", "gpt-4o", False),
    ("anthropic-claude-haiku-5-5-dev-20261221-215040", "claude-haiku-5-5", True),  # the ship pick
    ("anthropic-claude-sonnet-5-6-dev-g-flag-20261222-154900", "claude-sonnet-5-6", False),
]

# Grounding counts come from docs/results.md (not stored per-run in the DB).
_UNGROUNDED = (0, 1234)  # headline run: 0 ungrounded citations across 1234 held-out present fields
_FEWSHOT_UNGROUNDED = (1, 1282)

# Selective-prediction calibration (dev Haiku, 425 present predictions) — from docs/results.md.
_CONFIDENCE = {
    "accept_all_precision": 0.779,
    "coverage": [
        {"target": "≥ 90% precision", "pct": 0.73},
        {"target": "≥ 85% precision", "pct": 0.88},
    ],
    "bins": [
        {"label": "0.0 to 0.5", "n": 11, "mean_conf": 0.39, "accuracy": 0.36},
        {"label": "0.5 to 0.7", "n": 39, "mean_conf": 0.57, "accuracy": 0.21},
        {"label": "0.7 to 0.9", "n": 113, "mean_conf": 0.79, "accuracy": 0.69},
        {"label": "0.9 to 1.0", "n": 262, "mean_conf": 0.93, "accuracy": 0.92},
    ],
}


def _title(contract_id: str, extracted_name: str | None) -> str:
    if extracted_name and 3 < len(extracted_name) < 80:
        return extracted_name.strip()
    return contract_id.split("_")[0].replace("-", " ").title()


def _verdict(
    ft: FieldType, gold_present: bool, gold_val: str | None, pred_present: bool, pred_val: str | None
) -> str:
    """How the model's answer compares to the expert label, for one field."""
    if gold_present and pred_present:
        if ft is FieldType.CLAUSE_PRESENCE or values_match(ft, gold_val, pred_val):
            return "correct"
        return "wrong_value"
    if gold_present and not pred_present:
        return "missed"
    if not gold_present and pred_present:
        return "hallucinated"
    return "correct_absent"


def _pick(ids_arg: list[str], index: dict[str, Any]) -> list[str]:
    if ids_arg:
        return [c for c in ids_arg if c in index and index[c].has_text]
    dev = set(load_split("dev"))
    sized = [
        (c, index[c].txt_path.stat().st_size)
        for c in dev
        if c in index and index[c].has_text and _MIN_CHARS < index[c].txt_path.stat().st_size < _MAX_CHARS
    ]
    sized.sort(key=lambda x: x[1])
    return [c for c, _ in sized[:_N_SAMPLES]]


def _dashboard(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    o = con.execute(
        "select macro_f1, macro_precision, macro_recall, "
        "hallucination_rate, total_cost_usd, n_contracts from runs where run_id = ?",
        [_HEADLINE_RUN],
    ).fetchone()
    assert o is not None
    fs = con.execute("select macro_f1 from runs where run_id = ?", [_FEWSHOT_RUN]).fetchone()

    per_field = [
        {
            "name": r[0],
            "type": r[1],
            "f1": round(r[2], 3),
            "precision": round(r[3], 3),
            "recall": round(r[4], 3),
            "support": r[5],
        }
        for r in con.execute(
            "select field_name, field_type, f1, precision, recall, support from scores "
            "where run_id = ? and field_name <> 'Overall (macro)' order by f1 desc",
            [_HEADLINE_RUN],
        ).fetchall()
    ]

    curve = []
    for run_id, label, is_pick in _CURVE_RUNS:
        r = con.execute(
            "select macro_f1, total_cost_usd, n_contracts from runs where run_id = ?", [run_id]
        ).fetchone()
        if r:
            curve.append(
                {"model": label, "f1": round(r[0], 3), "cost": round(r[1] / max(r[2], 1), 4), "pick": is_pick}
            )

    return {
        "headline": {
            "model": _MODEL,
            "f1": round(o[0], 3),
            "ci_lo": 0.694,
            "ci_hi": 0.770,
            "precision": round(o[1], 3),
            "recall": round(o[2], 3),
            "hallucination": round(o[3], 3),
            "ungrounded": _UNGROUNDED[0],
            "ungrounded_of": _UNGROUNDED[1],
            "cost": round(o[4] / max(o[5], 1), 4),
            "n_test": o[5],
            "fewshot_f1": round(fs[0], 3) if fs else None,
            "fewshot_ungrounded": _FEWSHOT_UNGROUNDED[0],
            "fewshot_ungrounded_of": _FEWSHOT_UNGROUNDED[1],
        },
        "per_field": per_field,
        "cost_curve": curve,
        "confidence": _CONFIDENCE,
    }


def main() -> int:
    settings = load_settings()
    index = {r.contract_id: r for r in load_contract_index()}
    ids = _pick(sys.argv[1:], index)
    if not ids:
        print("No contracts selected.", file=sys.stderr)
        return 1

    provider = build_provider("anthropic", settings, model=_MODEL)
    cache = ResponseCache(settings.cache_dir)
    extractor = Extractor(provider, cache=cache, validator=Validator(GroundingMode.FLAG))
    gold_set = build_gold_set([index[c] for c in ids])

    samples = []
    for cid in ids:
        text = index[cid].txt_path.read_text(encoding="utf-8", errors="ignore")
        outcome = extractor.extract(cid, text)
        grounded = {v.field_key: v.grounded for v in outcome.verdicts}
        pred, gold = outcome.prediction, gold_set[cid]

        name_fp = pred.fields.get("document_name")
        title = _title(cid, name_fp.value if name_fp else None)

        fields, n_correct = [], 0
        for f in TARGET_FIELDS:
            fp, g = pred.fields[f.key], gold[f.key]
            verdict = _verdict(f.field_type, g.present, g.raw_value, fp.present, fp.value)
            if verdict in ("correct", "correct_absent"):
                n_correct += 1
            fields.append(
                {
                    "key": f.key,
                    "name": f.name,
                    "type": f.field_type.value,
                    "present": fp.present,
                    "value": fp.value,
                    "evidence_quote": fp.evidence_quote,
                    "grounded": grounded.get(f.key) if fp.present else None,
                    "confidence": round(fp.confidence, 2),
                    "gold_present": g.present,
                    "gold_value": g.raw_value,
                    "verdict": verdict,
                }
            )

        n_present = sum(1 for x in fields if x["present"])
        samples.append(
            {
                "contract_id": cid,
                "title": title,
                "char_count": len(text),
                "text": text,
                "cost_usd": round(outcome.result.cost_usd, 4),
                "model": _MODEL,
                "n_fields": len(fields),
                "n_present": n_present,
                "n_grounded": sum(1 for x in fields if x["grounded"] is True),
                "n_correct": n_correct,
                "fields": fields,
            }
        )
        print(f"  {cid[:46]:<46} present {n_present:>2}  agree {n_correct:>2}/{len(fields)}")

    con = duckdb.connect(str(settings.db_path), read_only=True)
    dashboard = _dashboard(con)
    con.close()

    _DATA.mkdir(parents=True, exist_ok=True)
    (_DATA / "dashboard.json").write_text(json.dumps(dashboard, indent=2), encoding="utf-8")
    (_DATA / "samples.json").write_text(
        json.dumps(
            {
                "model": _MODEL,
                "n_samples": len(samples),
                "source": "CUAD (Atticus Project, CC BY 4.0), dev split; precomputed, no live model calls.",
                "samples": samples,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nWrote dashboard.json + samples.json ({len(samples)} samples) → {_DATA}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
