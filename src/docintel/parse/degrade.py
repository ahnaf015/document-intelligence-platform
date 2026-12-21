"""Seeded degradation: turn a clean PDF into a plausible "scan" so the parser study has a hard case.

Real CUAD PDFs are born-digital, so a text-layer reader aces them. To show where parsers diverge we need
documents that *look* scanned: rendered to pixels (the text layer is gone), then skewed, blurred, down-sampled
to a low DPI, and speckled with noise. Everything is driven by one seed, so a given contract degrades to the
exact same bytes every run — reproducibility the whole project insists on.

The output is an **image-only PDF**: pypdf now reads nothing from it (demonstrating the text-layer cliff),
while OCR and vision have to work for their text.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from docintel.parse.render import render_pages


@dataclass(frozen=True, slots=True)
class DegradeConfig:
    """Knobs for the simulated scan. Defaults are 'bad fax', not 'destroyed'."""

    render_dpi: int = 150  # DPI the clean page is rasterized at before degrading
    max_skew_deg: float = 1.5  # random rotation, ± this many degrees
    blur_radius: float = 1.0  # Gaussian blur sigma
    downscale: float = 0.6  # shrink then restore, to wash out fine detail (low-DPI feel)
    noise_sigma: float = 12.0  # Gaussian pixel noise (0–255 scale)


def degrade_image(img: Image.Image, rng: np.random.Generator, cfg: DegradeConfig) -> Image.Image:
    """Apply skew → blur → down/up-scale → noise to one page image, deterministically given ``rng``."""
    angle = float(rng.uniform(-cfg.max_skew_deg, cfg.max_skew_deg))
    img = img.convert("L").rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor=255)
    img = img.filter(ImageFilter.GaussianBlur(cfg.blur_radius))
    w, h = img.size
    lo = Image.Resampling.BILINEAR
    small = img.resize((max(1, int(w * cfg.downscale)), max(1, int(h * cfg.downscale))), lo)
    img = small.resize((w, h), lo)
    arr = np.asarray(img, dtype=np.float32) + rng.normal(0.0, cfg.noise_sigma, size=(h, w))
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="L")


def degrade_pdf(
    src_pdf: Path,
    dst_pdf: Path,
    seed: int,
    cfg: DegradeConfig = DegradeConfig(),
    max_pages: int | None = None,
) -> int:
    """Render ``src_pdf``, degrade each page, write an image-only PDF to ``dst_pdf``. Returns page count."""
    rng = np.random.default_rng(seed)
    pages = [degrade_image(im, rng, cfg) for im in render_pages(src_pdf, cfg.render_dpi, max_pages)]
    if not pages:
        raise ValueError(f"no renderable pages in {src_pdf}")
    dst_pdf.parent.mkdir(parents=True, exist_ok=True)
    rgb = [p.convert("RGB") for p in pages]
    rgb[0].save(dst_pdf, save_all=True, append_images=rgb[1:])
    return len(pages)
