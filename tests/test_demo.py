"""Smoke tests for the live-demo FastAPI app.

Skipped automatically when the optional ``demo`` extra (fastapi + httpx) isn't installed — so the core
test gate never depends on it.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")  # required by fastapi.testclient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from demo.app import app  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

client = TestClient(app)


def test_health_ok() -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["n_samples"] >= 1


def test_list_samples_has_no_full_text() -> None:
    r = client.get("/api/samples")
    assert r.status_code == 200
    samples = r.json()["samples"]
    assert samples, "expected at least one precomputed sample"
    # The list endpoint must stay light — it must not ship the full contract text.
    assert "text" not in samples[0]
    assert samples[0]["n_present"] >= 0


def test_get_one_sample_is_complete_and_grounded() -> None:
    first = client.get("/api/samples").json()["samples"][0]
    r = client.get(f"/api/samples/{first['contract_id']}")
    assert r.status_code == 200
    s = r.json()
    assert s["text"]  # full contract text present on the detail endpoint
    assert len(s["fields"]) == s["n_fields"]
    # Every present field carries a grounded verdict (True/False), never null.
    for f in s["fields"]:
        if f["present"]:
            assert f["grounded"] in (True, False)


def test_unknown_sample_404() -> None:
    assert client.get("/api/samples/does-not-exist").status_code == 404


def test_index_served() -> None:
    r = client.get("/")
    assert r.status_code == 200
    assert "<!DOCTYPE html>" in r.text
