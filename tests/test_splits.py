"""Invariants for the committed split manifests (these files are tracked, so this always runs)."""

from docintel.data import load_all_splits, load_split


def test_expected_sizes() -> None:
    assert len(load_split("dev")) == 50
    assert len(load_split("test")) == 150
    assert len(load_split("pool")) == 310


def test_splits_are_disjoint() -> None:
    splits = load_all_splits()
    dev, test, pool = set(splits["dev"]), set(splits["test"]), set(splits["pool"])
    assert dev.isdisjoint(test)
    assert dev.isdisjoint(pool)
    assert test.isdisjoint(pool)


def test_splits_cover_all_510_contracts() -> None:
    splits = load_all_splits()
    everything = set(splits["dev"]) | set(splits["test"]) | set(splits["pool"])
    assert len(everything) == 510


def test_no_duplicate_ids_within_a_split() -> None:
    for name in ("dev", "test", "pool"):
        ids = load_split(name)
        assert len(ids) == len(set(ids))
