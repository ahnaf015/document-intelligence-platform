"""Render PDF pages to images — the shared front-end for OCR, vision, and the degradation harness.

Uses pypdfium2 (a self-contained PDFium wheel: no system Poppler needed), so page rendering is reproducible
across machines and CI.
"""

from __future__ import annotations

from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image


def render_pages(pdf_path: Path, dpi: int = 200, max_pages: int | None = None) -> list[Image.Image]:
    """Render each page of ``pdf_path`` to a PIL image at ``dpi`` (PDF user space is 72 dpi)."""
    pdf = pdfium.PdfDocument(str(pdf_path))
    try:
        count = len(pdf)
        if max_pages is not None:
            count = min(count, max_pages)
        scale = dpi / 72.0
        images: list[Image.Image] = []
        for i in range(count):
            page = pdf[i]
            bitmap = page.render(scale=scale)
            images.append(bitmap.to_pil())
        return images
    finally:
        pdf.close()
