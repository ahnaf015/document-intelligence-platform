"""The parser seam: every parser turns a PDF path into text, and reports what it cost.

One shape (``ParseResult``) for a text-layer reader, an OCR engine, or a vision model, so the study can line
them up on the same axes — quality, cost, latency — exactly as the ``LLMProvider`` seam does for extraction.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class ParseResult:
    """The text one parser extracted from one document, plus its accounting."""

    text: str
    n_pages: int
    cost_usd: float
    latency_s: float
    parser: str  # "pypdf" | "tesseract" | "vision:<model>"


@runtime_checkable
class Parser(Protocol):
    """Turns a PDF into text. Implementations: text-layer (pypdf), OCR (tesseract), vision (an LLM)."""

    name: str

    def parse(self, pdf_path: Path) -> ParseResult:
        """Extract text from ``pdf_path``. Never raises on an unreadable page — returns what it got."""
        ...
