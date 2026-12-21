"""Vision parser: render each page to an image and ask a multimodal LLM to transcribe it.

The "modern" answer to a scan — and the one the spec specifically wants weighed against OCR. It is the most
robust on degraded pages (a vision model reads through skew and noise that trip Tesseract) and the only parser
with a real **per-page dollar cost**, so it anchors the expensive end of the cost/quality curve.

The OpenAI client is injected, so the parser is unit-testable with a fake and the study can point it at any
vision-capable model. Cost is derived from reported token usage via the shared pricing table.
"""

from __future__ import annotations

import base64
import io
import time
from pathlib import Path
from typing import Any

from PIL import Image

from docintel.llm.pricing import cost_usd
from docintel.parse.base import ParseResult
from docintel.parse.render import render_pages

_TRANSCRIBE = (
    "You are an OCR engine. Transcribe ALL text visible in this contract page image, verbatim and in natural "
    "reading order. Do not summarize, explain, or add anything — output only the transcribed text."
)


def _png_data_url(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


class VisionParser:
    def __init__(
        self,
        client: Any,
        model: str = "gpt-4o-mini",
        dpi: int = 150,
        max_pages: int | None = None,
        max_tokens: int = 4096,
    ):
        self._client = client
        self._model = model
        self._dpi = dpi
        self._max_pages = max_pages
        self._max_tokens = max_tokens
        self.name = f"vision:{model}"

    def parse(self, pdf_path: Path) -> ParseResult:
        t0 = time.perf_counter()
        pages = render_pages(pdf_path, self._dpi, self._max_pages)
        texts: list[str] = []
        cost = 0.0
        for img in pages:
            resp = self._client.chat.completions.create(
                model=self._model,
                max_completion_tokens=self._max_tokens,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": _TRANSCRIBE},
                            {"type": "image_url", "image_url": {"url": _png_data_url(img)}},
                        ],
                    }
                ],
            )
            texts.append(resp.choices[0].message.content or "")
            usage = resp.usage
            cost += cost_usd(self._model, usage.prompt_tokens, usage.completion_tokens)
        return ParseResult(
            text="\n".join(texts),
            n_pages=len(pages),
            cost_usd=cost,
            latency_s=time.perf_counter() - t0,
            parser=self.name,
        )


def build_vision_parser(
    model: str = "gpt-4o-mini", api_key: str | None = None, **kwargs: Any
) -> VisionParser:
    """Construct a VisionParser backed by a real OpenAI client. ``api_key`` falls back to the env var."""
    from openai import OpenAI

    return VisionParser(OpenAI(api_key=api_key), model=model, **kwargs)
