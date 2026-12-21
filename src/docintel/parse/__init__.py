"""Parsing (M5): turn a contract PDF into text, and measure how well — and how cheaply — each parser does it.

The question this package answers is the one every real document-AI system faces: **which parser?** A PDF
with a clean text layer is almost free to read with ``pypdf``; a scanned or degraded page has no text layer at
all and needs OCR or a vision model, which cost more and introduce their own errors. This package makes that
trade-off measurable: one ``Parser`` seam, a seeded degradation harness to simulate scans, and a
character-error-rate metric — so parse quality is scored apart from the downstream extraction F1 it drives.

Everything here is optional (the ``parse`` extra); the core extraction pipeline never imports it.
"""

from docintel.parse.base import Parser, ParseResult
from docintel.parse.ocr_parser import TesseractParser, tesseract_available
from docintel.parse.pypdf_parser import PypdfParser
from docintel.parse.quality import char_error_rate
from docintel.parse.vision_parser import VisionParser, build_vision_parser

__all__ = [
    "ParseResult",
    "Parser",
    "PypdfParser",
    "TesseractParser",
    "VisionParser",
    "build_vision_parser",
    "char_error_rate",
    "tesseract_available",
]
