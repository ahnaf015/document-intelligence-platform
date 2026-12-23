#!/usr/bin/env python3
"""Precompute extraction results for a few sample contracts → ``demo/data/samples.json``.

The live demo serves this static file: **no API key, no cost, no abuse surface.** It is the real
pipeline's output (same ``Extractor``, grounding + confidence), frozen for a curated handful of
contracts. Because the dev responses are already in the on-disk cache, this runs for $0 (all cache
hits); run it from the project root with keys in ``.env`` so a cache miss can fall back to a real call.

    uv run python demo/precompute.py                 # auto-pick ~5 readable dev contracts
    uv run python demo/precompute.py <id> <id> ...    # explicit contract ids
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from docintel.config import load_settings  # noqa: E402
from docintel.data import load_contract_index, load_split  # noqa: E402
from docintel.extract import Extractor, ResponseCache  # noqa: E402
from docintel.llm import build_provider  # noqa: E402
from docintel.schema import TARGET_FIELDS  # noqa: E402
from docintel.validate import GroundingMode, Validator  # noqa: E402

_OUT = Path(__file__).resolve().parent / "data" / "samples.json"
_MODEL = "claude-haiku-5-5"
# A readable size band: big enough to be clause-rich, small enough to render in the browser.
_MIN_CHARS, _MAX_CHARS = 8_000, 45_000
_N_SAMPLES = 5


def _title(contract_id: str, extracted_name: str | None) -> str:
    """Prefer the model's extracted document name; fall back to a cleaned filename stem."""
    if extracted_name and 3 < len(extracted_name) < 80:
        return extracted_name.strip()
    head = contract_id.split("_")[0]
    return head.replace("-", " ").title()


def _pick_contracts(ids_arg: list[str]) -> list[str]:
    dev = set(load_split("dev"))
    index = {r.contract_id: r for r in load_contract_index()}
    if ids_arg:
        return [c for c in ids_arg if c in index and index[c].has_text]
    sized = [
        (c, index[c].txt_path.stat().st_size)
        for c in dev
        if c in index and index[c].has_text and _MIN_CHARS < index[c].txt_path.stat().st_size < _MAX_CHARS
    ]
    sized.sort(key=lambda x: x[1])
    return [c for c, _ in sized[:_N_SAMPLES]]


def main() -> int:
    settings = load_settings()
    index = {r.contract_id: r for r in load_contract_index()}
    ids = _pick_contracts(sys.argv[1:])
    if not ids:
        print("No contracts selected.", file=sys.stderr)
        return 1

    provider = build_provider("anthropic", settings, model=_MODEL)
    cache = ResponseCache(settings.cache_dir)
    extractor = Extractor(provider, cache=cache, validator=Validator(GroundingMode.FLAG))

    samples = []
    for cid in ids:
        text = index[cid].txt_path.read_text(encoding="utf-8", errors="ignore")
        outcome = extractor.extract(cid, text)
        grounded = {v.field_key: v.grounded for v in outcome.verdicts}
        pred = outcome.prediction

        extracted_name = pred.fields.get("document_name")
        title = _title(cid, extracted_name.value if extracted_name else None)

        fields = []
        for f in TARGET_FIELDS:
            fp = pred.fields[f.key]
            fields.append(
                {
                    "key": f.key,
                    "name": f.name,
                    "type": f.field_type.value,
                    "present": fp.present,
                    "value": fp.value,
                    "evidence_quote": fp.evidence_quote,
                    "grounded": grounded.get(f.key) if fp.present else None,
                    "low_confidence": fp.low_confidence,
                    "confidence": round(fp.confidence, 2),
                }
            )

        n_present = sum(1 for x in fields if x["present"])
        n_grounded = sum(1 for x in fields if x["grounded"] is True)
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
                "n_grounded": n_grounded,
                "fields": fields,
            }
        )
        print(f"  {cid[:50]:<50} present {n_present:>2}/{len(fields)}  grounded {n_grounded:>2}  "
              f"${outcome.result.cost_usd:.4f}")

    _OUT.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "model": _MODEL,
        "n_samples": len(samples),
        "source": "CUAD (Atticus Project, CC BY 4.0) — dev split; precomputed, no live model calls.",
        "samples": samples,
    }
    _OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    total = sum(s["cost_usd"] for s in samples)
    print(f"\nWrote {len(samples)} samples → {_OUT}  (precompute cost ${total:.4f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
