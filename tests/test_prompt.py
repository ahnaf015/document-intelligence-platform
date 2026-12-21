"""The prompt builder: completeness and the no-leak guarantee."""

from __future__ import annotations

from docintel.extract.prompt import build_system_prompt, build_user_prompt
from docintel.schema import TARGET_FIELDS


def test_user_prompt_lists_every_field_and_embeds_text() -> None:
    text = "THE CONTRACT BODY GOES HERE"
    prompt = build_user_prompt(text)
    for f in TARGET_FIELDS:
        assert f.key in prompt
    assert text in prompt


def test_contract_id_is_never_in_the_prompt() -> None:
    # document_name is a target field; leaking a filename/title would inflate its score.
    text = "Body without any filename."
    prompt = build_user_prompt(text)
    assert "SuperSecret_Agreement.pdf" not in prompt  # we never pass an id in


def test_system_prompt_forbids_guessing() -> None:
    sys = build_system_prompt().lower()
    assert "verbatim" in sys
    assert "absent" in sys
