"""Text-layer parser: the free baseline. Reads the embedded text a born-digital PDF already carries.

Near-perfect and almost instant on native PDFs — and near-useless on a scan, which has no text layer at all.
That contrast is the whole point of the parsing study: pypdf sets the "free when it works" end of the curve.
"""

from __future__ import annotations

import time
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from docintel.parse.base import ParseResult


class PypdfParser:
    name = "pypdf"

    def parse(self, pdf_path: Path) -> ParseResult:
        t0 = time.perf_counter()
        try:
            reader = PdfReader(str(pdf_path))
            pages = [(page.extract_text() or "") for page in reader.pages]
        except (PyPdfError, ValueError, OSError):
            # A malformed or image-only PDF yields no text rather than crashing the study.
            pages = []
        return ParseResult(
            text="\n".join(pages),
            n_pages=len(pages),
            cost_usd=0.0,
            latency_s=time.perf_counter() - t0,
            parser=self.name,
        )
