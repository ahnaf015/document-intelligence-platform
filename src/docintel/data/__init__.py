"""Data access for CUAD: loading, normalising, and joining the messy label/document files."""

from docintel.data.cuad import (
    ContractRecord,
    clause_is_present,
    default_cuad_dir,
    load_contract_index,
    normalize_key,
)
from docintel.data.splits import SplitName, load_all_splits, load_split, splits_dir

__all__ = [
    "ContractRecord",
    "SplitName",
    "clause_is_present",
    "default_cuad_dir",
    "load_all_splits",
    "load_contract_index",
    "load_split",
    "normalize_key",
    "splits_dir",
]
