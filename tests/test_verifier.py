"""Tests for the verifier/critic pass, on the mock provider."""

from __future__ import annotations

from typing import Any

from docintel.llm.mock import MockProvider
from docintel.validate.verifier import Verifier, VerifyItem, build_verify_prompt

_ITEMS = (
    VerifyItem("audit_rights", "Audit Rights", "a right to audit records", "Buyer may audit records"),
    VerifyItem("change_of_control", "Change of Control", "a change-of-control clause", "This is a heading"),
)


def test_prompt_lists_items_and_quotes() -> None:
    p = build_verify_prompt(_ITEMS)
    assert "audit_rights" in p and "change_of_control" in p
    assert "Buyer may audit" in p


def test_verifier_returns_a_verdict_per_item() -> None:
    def responder(system: str, user: str) -> dict[str, Any]:  # noqa: ARG001
        return {
            "audit_rights": {"established": True},
            "change_of_control": {"established": False},
        }

    verdicts, result = Verifier(MockProvider(responder=responder)).verify("c1", _ITEMS)
    assert verdicts == {"audit_rights": True, "change_of_control": False}
    assert result is not None


def test_no_items_makes_no_call() -> None:
    verdicts, result = Verifier(MockProvider()).verify("c1", ())
    assert verdicts == {} and result is None


def test_items_without_a_quote_are_skipped() -> None:
    items = (VerifyItem("audit_rights", "Audit Rights", "desc", ""),)
    verdicts, result = Verifier(MockProvider()).verify("c1", items)
    assert verdicts == {} and result is None
