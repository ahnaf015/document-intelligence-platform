"""OCR parser: render each page to an image and read it with Tesseract.

This is the classic answer to "the text layer is gone": rasterize and recognize. It has no per-document
dollar cost, but it trades money for **time and error** — rendering + OCR is orders of magnitude slower than
reading a text layer, and it introduces recognition mistakes that worsen as the page degrades. That trade is
what the study measures against the (free, perfect-on-clean) text layer and the (paid, robust) vision model.

Needs the system ``tesseract`` binary (e.g. ``sudo apt install tesseract-ocr``); call
:func:`tesseract_available` to check before constructing one.
"""

from __future__ import annotations

import shutil
import time
from pathlib import Path

import pytesseract

from docintel.parse.base import ParseResult
from docintel.parse.render import render_pages


def tesseract_available() -> bool:
    """True if the Tesseract binary is on PATH."""
    return shutil.which("tesseract") is not None


class TesseractParser:
    name = "tesseract"

    def __init__(self, dpi: int = 300, lang: str = "eng"):
        # 300 DPI is Tesseract's sweet spot; lower loses small type, higher mostly just costs time.
        self._dpi = dpi
        self._lang = lang

    def parse(self, pdf_path: Path) -> ParseResult:
        t0 = time.perf_counter()
        pages = render_pages(pdf_path, self._dpi)
        texts = [pytesseract.image_to_string(img, lang=self._lang) for img in pages]
        return ParseResult(
            text="\n".join(texts),
            n_pages=len(pages),
            cost_usd=0.0,  # local OCR: the cost is latency/compute, not dollars (see latency_s)
            latency_s=time.perf_counter() - t0,
            parser=self.name,
        )
