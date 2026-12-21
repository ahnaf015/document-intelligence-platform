"""Load the locked dev/test/pool split manifests committed under data/splits/.

These manifests are small JSON files tracked in git (unlike the raw CUAD data), so splits are stable and
reproducible across machines and CI without needing the dataset present.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

SplitName = Literal["dev", "test", "pool"]

_SPLITS_DIR = Path(__file__).resolve().parents[3] / "data" / "splits"


def splits_dir() -> Path:
    return _SPLITS_DIR


def load_split(name: SplitName) -> list[str]:
    """Return the sorted list of contract ids in a split."""
    path = _SPLITS_DIR / f"{name}.json"
    if not path.exists():
        raise FileNotFoundError(f"{path} not found. Run scripts/make_splits.py first.")
    data = json.loads(path.read_text(encoding="utf-8"))
    ids = data["contract_ids"]
    if not isinstance(ids, list):
        raise ValueError(f"{path}: 'contract_ids' is not a list")
    return [str(x) for x in ids]


def load_all_splits() -> dict[str, list[str]]:
    """Return {split_name: contract_ids} for all three splits."""
    return {name: load_split(name) for name in ("dev", "test", "pool")}
