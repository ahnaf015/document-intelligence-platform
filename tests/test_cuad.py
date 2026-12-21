"""Tests for CUAD loading: normalisation, presence detection, and (data-gated) the full join."""

import pytest

from docintel.data import (
    clause_is_present,
    default_cuad_dir,
    load_contract_index,
    normalize_key,
)


class TestNormalizeKey:
    def test_strips_extension_and_case(self) -> None:
        assert normalize_key("Supply Agreement.PDF") == normalize_key("supply agreement.txt")

    def test_folds_accents(self) -> None:
        # 'É' must fold to 'E', not be dropped, so accented titles match ASCII text files.
        assert normalize_key("LECLANCHÉ S.A. - Deal.PDF") == normalize_key("LECLANCHE S.A. - Deal.txt")

    def test_strips_extension_with_trailing_quote(self) -> None:
        # CUAD has a filename ending `.PDF'` — the extension must not leak into the key.
        assert normalize_key("KALLO-ALLIANCE.PDF'") == normalize_key("KALLO-ALLIANCE")

    def test_ignores_whitespace_and_punctuation(self) -> None:
        assert normalize_key("  A&B,  Inc. - Deal  ") == normalize_key("ab-inc-deal")


class TestClauseIsPresent:
    def test_empty_list_is_absent(self) -> None:
        assert clause_is_present("[]") is False

    def test_blank_is_absent(self) -> None:
        assert clause_is_present("") is False
        assert clause_is_present("   ") is False

    def test_nonempty_list_is_present(self) -> None:
        assert clause_is_present("['This Agreement is governed by Delaware law.']") is True

    def test_list_of_blank_is_absent(self) -> None:
        assert clause_is_present("['']") is False

    def test_plain_text_is_present(self) -> None:
        assert clause_is_present("Delaware") is True


# --- data-gated integration test (skips when CUAD isn't downloaded, e.g. in CI) ---
_HAS_DATA = (default_cuad_dir() / "master_clauses.csv").exists()


@pytest.mark.skipif(not _HAS_DATA, reason="CUAD data not present")
def test_full_join_recovers_all_contracts() -> None:
    records = load_contract_index()
    assert len(records) == 510
    assert all(r.has_text for r in records), "every contract should join to a text file after normalisation"
