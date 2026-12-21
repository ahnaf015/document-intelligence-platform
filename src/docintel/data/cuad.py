"""Load and join CUAD's label CSV to its contract text files.

The M1 EDA surfaced several data-quality quirks this module exists to absorb, so the rest of the
codebase can treat CUAD as clean:
  - 12 of 510 `Filename` values don't match a txt/pdf stem on a raw compare (trailing spaces, stray
    quotes like `.PDF'`, casing, accents) — all recovered by `normalize_key`;
  - PDF extensions are mixed-case (`.pdf` vs `.PDF`);
  - one answer-column header is malformed (`- Answer` with a stray space) — handled in the field registry.

The join is done on a normalised key (alphanumerics only, lower-cased), which recovers the mismatches
without risky fuzzy heuristics.
"""

from __future__ import annotations

import ast
import csv
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

# master_clauses.csv has large cells (stringified lists of clause spans); raise the field limit.
csv.field_size_limit(10_000_000)


def default_cuad_dir() -> Path:
    """Repo-relative location of the extracted CUAD v1 dataset."""
    return Path(__file__).resolve().parents[3] / "data" / "raw" / "CUAD_v1"


def normalize_key(name: str) -> str:
    """Collapse a filename/title to a join key so CUAD's dirty names still match their text files.

    Steps, each fixing a real mismatch seen in the EDA:
      1. Unicode-fold accents (``É`` -> ``E``) so accented titles match their ASCII text files.
      2. Strip surrounding whitespace/quotes, then a trailing ``.pdf``/``.txt`` even when followed by
         stray quotes (``.PDF'``), so the extension never leaks into the key.
      3. Keep alphanumerics only, lower-cased.
    """
    folded = unicodedata.normalize("NFKD", name)
    folded = "".join(c for c in folded if not unicodedata.combining(c))
    stem = folded.strip().strip("'\"")
    stem = re.sub(r"\.(pdf|txt)['\"]*\s*$", "", stem, flags=re.IGNORECASE)
    return re.sub(r"[^a-z0-9]+", "", stem.lower())


def clause_is_present(clause_cell: str) -> bool:
    """A CUAD category is present in a contract iff its clause cell holds a non-empty list of spans."""
    cell = clause_cell.strip()
    if not cell or cell in ("[]", '""'):
        return False
    try:
        parsed = ast.literal_eval(cell)
    except (ValueError, SyntaxError):
        return bool(cell)
    if isinstance(parsed, list):
        return any(str(item).strip() for item in parsed)
    return bool(str(parsed).strip())


@dataclass(frozen=True, slots=True)
class ContractRecord:
    """One contract: its label row plus a resolved path to its extracted text (if the join succeeded)."""

    contract_id: str  # the raw `Filename` value from the CSV (stable id)
    key: str  # normalised join key
    row: dict[str, str]  # the full master_clauses.csv row
    txt_path: Path | None  # resolved full_contract_txt path, or None if unmatched
    char_len: int | None  # length of the text in characters, or None if unmatched

    @property
    def has_text(self) -> bool:
        return self.txt_path is not None


def _build_txt_index(txt_dir: Path) -> dict[str, Path]:
    index: dict[str, Path] = {}
    for p in txt_dir.glob("*.txt"):
        index.setdefault(normalize_key(p.name), p)
    return index


def load_contract_index(cuad_dir: Path | None = None) -> list[ContractRecord]:
    """Load every contract from master_clauses.csv, joined to its text file on the normalised key."""
    root = cuad_dir or default_cuad_dir()
    csv_path = root / "master_clauses.csv"
    txt_dir = root / "full_contract_txt"
    if not csv_path.exists():
        raise FileNotFoundError(f"{csv_path} not found. Run scripts/download_cuad.sh first.")

    txt_index = _build_txt_index(txt_dir)
    records: list[ContractRecord] = []
    with csv_path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            contract_id = row["Filename"]
            key = normalize_key(contract_id)
            txt_path = txt_index.get(key)
            char_len = len(txt_path.read_text(encoding="utf-8", errors="ignore")) if txt_path else None
            records.append(ContractRecord(contract_id, key, row, txt_path, char_len))
    return records
