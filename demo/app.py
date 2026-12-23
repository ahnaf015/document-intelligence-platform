"""FastAPI app for the live demo — serves the precomputed showcase and a small JSON API.

Design: **the server never calls a model.** It reads ``demo/data/samples.json`` (frozen output of the
real ``Extractor``) and serves it. That makes the public demo free, deterministic, and impossible to
abuse — the right default for a portfolio. A live "bring-your-own-key" mode is a clean future add behind
this same seam.

Run locally:   uv run uvicorn demo.app:app --reload
Deployed:      Render web service (see ../Dockerfile); start command
               ``uvicorn demo.app:app --host 0.0.0.0 --port $PORT``.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

_HERE = Path(__file__).resolve().parent
_DATA = _HERE / "data" / "samples.json"
_DASHBOARD = _HERE / "data" / "dashboard.json"
_STATIC = _HERE / "static"

app = FastAPI(
    title="Document Intelligence Platform — demo",
    description="Validated, grounded JSON extraction from commercial contracts (precomputed showcase).",
    version="1.0.0",
)


@lru_cache(maxsize=1)
def _load() -> dict[str, Any]:
    if not _DATA.exists():
        raise RuntimeError(f"{_DATA} not found — run `python demo/precompute.py` first.")
    data: dict[str, Any] = json.loads(_DATA.read_text(encoding="utf-8"))
    return data


@lru_cache(maxsize=1)
def _load_dashboard() -> dict[str, Any]:
    if not _DASHBOARD.exists():
        raise RuntimeError(f"{_DASHBOARD} not found — run `python demo/precompute.py` first.")
    data: dict[str, Any] = json.loads(_DASHBOARD.read_text(encoding="utf-8"))
    return data


def _summary(sample: dict[str, Any]) -> dict[str, Any]:
    """A sample without its (large) contract text — for the list endpoint."""
    return {k: v for k, v in sample.items() if k != "text"}


@app.get("/api/health")
def health() -> dict[str, Any]:
    data = _load()
    return {"status": "ok", "model": data["model"], "n_samples": data["n_samples"]}


@app.get("/api/dashboard")
def dashboard() -> JSONResponse:
    return JSONResponse(_load_dashboard())


@app.get("/api/samples")
def list_samples() -> JSONResponse:
    data = _load()
    return JSONResponse(
        {
            "model": data["model"],
            "source": data["source"],
            "samples": [_summary(s) for s in data["samples"]],
        }
    )


@app.get("/api/samples/{contract_id}")
def get_sample(contract_id: str) -> JSONResponse:
    data = _load()
    for s in data["samples"]:
        if s["contract_id"] == contract_id:
            return JSONResponse(s)
    raise HTTPException(status_code=404, detail="Unknown contract id")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(_STATIC / "index.html")


# Static assets (css/js). Mounted last so it doesn't shadow the API routes above.
app.mount("/static", StaticFiles(directory=_STATIC), name="static")
