"""Tests for the parsing foundation: CER metric, seeded degradation, and (data-gated) the pypdf parser."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from docintel.data.cuad import default_cuad_dir
from docintel.parse import (
    Parser,
    ParseResult,
    PypdfParser,
    TesseractParser,
    VisionParser,
    char_error_rate,
    tesseract_available,
)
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


# --- vision parser: tested with a fake client + a Pillow image-PDF (no CUAD data, no real API) ---
class _FakeUsage:
    prompt_tokens = 1000
    completion_tokens = 50


class _FakeResp:
    def __init__(self) -> None:
        self.choices = [type("C", (), {"message": type("M", (), {"content": "DELAWARE LAW"})()})()]
        self.usage = _FakeUsage()


class _FakeClient:
    """Records how many vision calls were made and returns a canned transcription."""

    def __init__(self) -> None:
        self.calls = 0
        self.chat = type("Chat", (), {"completions": self})()

    def create(self, **kwargs: object) -> _FakeResp:
        self.calls += 1
        return _FakeResp()


def _image_pdf(path: Path, pages: int) -> None:
    imgs = [Image.new("RGB", (120, 160), color="white") for _ in range(pages)]
    imgs[0].save(path, save_all=True, append_images=imgs[1:])


def test_vision_parser_transcribes_each_page_and_costs(tmp_path: Path) -> None:
    pdf = tmp_path / "doc.pdf"
    _image_pdf(pdf, pages=3)
    client = _FakeClient()
    result = VisionParser(client, model="gpt-4o-mini").parse(pdf)
    assert client.calls == 3  # one vision call per page
    assert result.n_pages == 3
    assert "DELAWARE" in result.text
    # 3 pages × (1000 in @ $0.15/M + 50 out @ $0.60/M) = 3 × (0.00015 + 0.00003)
    assert result.cost_usd == pytest.approx(3 * (1000 / 1e6 * 0.15 + 50 / 1e6 * 0.60))


def test_vision_parser_respects_max_pages(tmp_path: Path) -> None:
    pdf = tmp_path / "doc.pdf"
    _image_pdf(pdf, pages=5)
    client = _FakeClient()
    VisionParser(client, max_pages=2).parse(pdf)
    assert client.calls == 2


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


@pytest.mark.skipif(
    _A_PDF is None or not tesseract_available(), reason="needs CUAD PDFs and the tesseract binary"
)
def test_tesseract_reads_text_the_layer_lost(tmp_path: Path) -> None:
    # OCR must recover text from an image-only PDF that defeats pypdf.
    dst = tmp_path / "scan.pdf"
    degrade_pdf(_A_PDF, dst, seed=1, max_pages=1)  # type: ignore[arg-type]
    result = TesseractParser().parse(dst)
    assert isinstance(result, ParseResult)
    assert len(result.text.strip()) > 100  # OCR recovered real text pypdf could not
    assert result.latency_s > 0.0
