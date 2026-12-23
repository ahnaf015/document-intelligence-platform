"""The contract-vocabulary glossary: completeness, and that it's a clean on/off prompt block."""

from __future__ import annotations

from docintel.extract.glossary import build_glossary_block, glossary_note
from docintel.extract.prompt import build_user_prompt
from docintel.schema import TARGET_FIELDS


def test_every_target_field_has_a_note() -> None:
    # A missing note would silently drop a field from the domain context — fail loudly instead.
    for f in TARGET_FIELDS:
        assert glossary_note(f.key), f"no glossary note for {f.key}"


def test_block_mentions_every_field_key() -> None:
    block = build_glossary_block()
    for f in TARGET_FIELDS:
        assert f.key in block


def test_glossary_disambiguates_the_classic_confusions() -> None:
    # The notes earn their keep only if they separate the fields models conflate.
    block = build_glossary_block().lower()
    assert "auto" in block and "renewal" in block  # notice-to-terminate vs general termination
    assert "carve-out" in block or "not limited" in block  # uncapped = exceptions to a cap
    assert "venue" in block or "forum" in block  # governing law vs venue


def test_user_prompt_is_unchanged_without_glossary() -> None:
    text = "CONTRACT BODY"
    assert build_user_prompt(text, glossary="") == build_user_prompt(text)


def test_user_prompt_embeds_glossary_when_given() -> None:
    text = "CONTRACT BODY"
    block = build_glossary_block()
    prompt = build_user_prompt(text, glossary=block)
    assert block in prompt
    assert text in prompt
    # Glossary precedes the contract body so the model reads vocabulary first.
    assert prompt.index(block) < prompt.index(text)
