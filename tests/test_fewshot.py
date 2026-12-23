"""Tests for few-shot exemplar rendering and prompt insertion."""

from __future__ import annotations

from docintel.extract.fewshot import Exemplar, build_examples_block
from docintel.extract.prompt import build_user_prompt
from docintel.schema import TARGET_FIELDS

_SPEC = {f.key: f for f in TARGET_FIELDS}


def test_empty_exemplars_render_nothing() -> None:
    assert build_examples_block([]) == ""


def test_block_lists_each_exemplar() -> None:
    ex = [
        Exemplar(_SPEC["governing_law"], "laws of Delaware", 'present=true, value="Delaware"'),
        Exemplar(_SPEC["audit_rights"], "Buyer may audit records", "present=true"),
    ]
    block = build_examples_block(ex)
    assert "governing_law" in block and "audit_rights" in block
    assert "Delaware" in block
    assert "OTHER contracts" in block  # must flag examples as not the contract under extraction


def test_user_prompt_inserts_examples_before_contract() -> None:
    block = "EXAMPLES — illustrative"
    prompt = build_user_prompt("THE CONTRACT BODY", examples=block)
    assert block in prompt
    assert prompt.index(block) < prompt.index("THE CONTRACT BODY")


def test_user_prompt_without_examples_is_unchanged() -> None:
    assert "EXAMPLES" not in build_user_prompt("body", examples="")
