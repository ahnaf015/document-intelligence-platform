"""Tests for the parsing foundation: CER metric, seeded degradation, and (data-gated) the pypdf parser."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from docintel.data.cuad import default_cuad_dir
from docintel.parse import Parser, ParseResult, PypdfParser, char_error_rate
from docintel.parse.degrade import DegradeConfig, degrade_image, degrade_pdf


class TestCharErrorRate:
    def test_identical_is_zero(self) -> None:
        assert char_error_rate("Hello World", "hello   world") == 0.0  # norm folds case/space

    def test_empty_reference(self) -> None:
        assert char_error_rate("", "") == 0.0
        assert char_error_rate("spurious", "") == 1.0  # text invented where there was none

    def test_total_miss_is_high(self) -> None:
        assert char_error_rate("", "a real contract clause") == 1.0

    def test_partial_error_is_between(self) -> None:
        cer = char_error_rate("the agreement", "the agreenent")  # one substitution of ~13 chars
        assert 0.0 < cer < 0.2


def _white_page() -> Image.Image:
    return Image.new("L", (200, 260), color=255)


class TestDegradeImage:
    def test_preserves_size_and_is_grayscale(self) -> None:
        out = degrade_image(_white_page(), np.random.default_rng(0), DegradeConfig())
        assert out.size == (200, 260)
        assert out.mode == "L"

    def test_same_seed_is_deterministic(self) -> None:
        a = degrade_image(_white_page(), np.random.default_rng(7), DegradeConfig())
        b = degrade_image(_white_page(), np.random.default_rng(7), DegradeConfig())
        assert np.array_equal(np.asarray(a), np.asarray(b))

    def test_different_seed_differs(self) -> None:
        a = degrade_image(_white_page(), np.random.default_rng(1), DegradeConfig())
        b = degrade_image(_white_page(), np.random.default_rng(2), DegradeConfig())
        assert not np.array_equal(np.asarray(a), np.asarray(b))


def test_pypdf_parser_satisfies_protocol() -> None:
    assert isinstance(PypdfParser(), Parser)


# --- data-gated: needs the real CUAD PDFs (skips in CI) ---
_PDF_DIR = default_cuad_dir() / "full_contract_pdf"
_A_PDF = next(_PDF_DIR.rglob("*.PDF"), None) if _PDF_DIR.exists() else None


@pytest.mark.skipif(_A_PDF is None, reason="CUAD PDFs not present")
def test_pypdf_reads_native_text() -> None:
    result = PypdfParser().parse(_A_PDF)  # type: ignore[arg-type]
    assert isinstance(result, ParseResult)
    assert result.n_pages > 0
    assert len(result.text.strip()) > 200  # a real contract has plenty of text-layer text
    assert result.cost_usd == 0.0


@pytest.mark.skipif(_A_PDF is None, reason="CUAD PDFs not present")
def test_degraded_pdf_defeats_text_layer(tmp_path: Path) -> None:
    dst = tmp_path / "scan.pdf"
    n = degrade_pdf(_A_PDF, dst, seed=1, max_pages=2)  # type: ignore[arg-type]
    assert n >= 1 and dst.exists()
    # The degraded PDF is image-only: the text-layer reader now gets (almost) nothing.
    degraded_text = PypdfParser().parse(dst).text
    assert len(degraded_text.strip()) < 50
