"""The dynamic extraction model and its conversion to scorer predictions."""

from __future__ import annotations

from typing import Any

from docintel.schema import TARGET_FIELDS
from docintel.schema.extraction import ExtractedField, extraction_model, extraction_to_prediction


def test_model_has_one_field_per_target() -> None:
    model = extraction_model()
    assert set(model.model_fields) == {f.key for f in TARGET_FIELDS}


def test_schema_is_strict_shaped() -> None:
    schema = extraction_model().model_json_schema()
    # The per-field object is factored into $defs and reused.
    assert "ExtractedField" in schema["$defs"]
    props = schema["$defs"]["ExtractedField"]["properties"]
    assert set(props) == {"present", "value", "evidence_quote", "page", "confidence"}


def test_conversion_present_value_and_evidence() -> None:
    model = extraction_model()
    payload: dict[str, Any] = {
        f.key: {"present": False, "value": None, "evidence_quote": None, "page": None} for f in TARGET_FIELDS
    }
    payload["parties"] = {
        "present": True,
        "value": "Acme Inc; Beta LLC",
        "evidence_quote": "between Acme Inc and Beta LLC",
        "page": None,
    }
    inst = model.model_validate(payload)
    pred = extraction_to_prediction("c1", inst)

    assert pred.contract_id == "c1"
    assert pred.fields["parties"].present is True
    assert pred.fields["parties"].value == "Acme Inc; Beta LLC"
    assert pred.fields["parties"].evidence_quote == "between Acme Inc and Beta LLC"
    # Absent field: present False, value cleared.
    assert pred.fields["governing_law"].present is False
    assert pred.fields["governing_law"].value is None


def test_absent_field_value_is_dropped_even_if_model_emits_one() -> None:
    model = extraction_model()
    payload = {
        f.key: {"present": False, "value": "junk", "evidence_quote": None, "page": None}
        for f in TARGET_FIELDS
    }
    pred = extraction_to_prediction("c1", model.model_validate(payload))
    assert all(fp.value is None for fp in pred.fields.values())


def test_extracted_field_defaults() -> None:
    f = ExtractedField(present=False)
    assert f.value is None and f.evidence_quote is None and f.page is None
