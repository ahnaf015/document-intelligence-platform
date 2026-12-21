"""The parsing study: run each parser on a clean and a degraded copy of each contract, with caching.

Two things make this cheap to iterate on: a **content cache** (a parser's output for a given contract+variant
is written to disk, so the expensive vision calls are paid once) and a **seeded degraded copy** (reproducible
byte-for-byte). The harness only parses and caches; the script layers downstream extraction + scoring on top,
so this module has no LLM or scorer dependency and stays easy to test.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path

from docintel.data.cuad import default_cuad_dir, normalize_key
from docintel.parse.base import Parser, ParseResult
from docintel.parse.degrade import DegradeConfig, degrade_pdf

_DEFAULT_DEGRADE = DegradeConfig()


def build_pdf_index(pdf_dir: Path | None = None) -> dict[str, Path]:
    """Map each contract's normalized key to its PDF path (mixed-case extensions, nested Part_* folders)."""
    root = pdf_dir or (default_cuad_dir() / "full_contract_pdf")
    index: dict[str, Path] = {}
    for p in root.rglob("*"):
        if p.suffix.lower() == ".pdf":
            index.setdefault(normalize_key(p.name), p)
    return index


def seed_for(contract_id: str) -> int:
    """A stable per-contract seed, so each contract degrades the same way every run."""
    return int(hashlib.sha256(contract_id.encode()).hexdigest()[:8], 16)


def _safe(name: str) -> str:
    for ch in "/\\ :\t":
        name = name.replace(ch, "_")
    return name


def ensure_degraded(
    src_pdf: Path,
    contract_id: str,
    work_dir: Path,
    cfg: DegradeConfig = _DEFAULT_DEGRADE,
    max_pages: int | None = None,
) -> Path:
    """Create (once) the seeded degraded image-PDF for a contract and return its path."""
    work_dir.mkdir(parents=True, exist_ok=True)
    dst = work_dir / f"{_safe(contract_id)}.pdf"
    if not dst.exists():
        degrade_pdf(src_pdf, dst, seed=seed_for(contract_id), cfg=cfg, max_pages=max_pages)
    return dst


def cached_parse(
    parser: Parser,
    pdf_path: Path,
    contract_id: str,
    variant: str,
    cache_dir: Path,
) -> ParseResult:
    """Parse with a disk cache keyed by (parser, variant, contract) — so vision is paid at most once."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / f"{_safe(parser.name)}__{variant}__{_safe(contract_id)}.json"
    if cache_file.exists():
        return ParseResult(**json.loads(cache_file.read_text(encoding="utf-8")))
    result = parser.parse(pdf_path)
    cache_file.write_text(json.dumps(asdict(result)), encoding="utf-8")
    return result
