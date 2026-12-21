"""Invariants for the target-field registry."""

from docintel.schema import TARGET_FIELDS, FieldType, fields_by_type, get_field


def test_sixteen_unique_fields() -> None:
    assert len(TARGET_FIELDS) == 16
    keys = [f.key for f in TARGET_FIELDS]
    assert len(set(keys)) == 16, "field keys must be unique"


def test_all_five_types_present() -> None:
    present = {f.field_type for f in TARGET_FIELDS}
    assert present == set(FieldType), "every field type should have at least one field"


def test_keys_are_snake_case() -> None:
    for f in TARGET_FIELDS:
        assert f.key.islower()
        assert " " not in f.key and "-" not in f.key


def test_positive_rate_in_unit_range() -> None:
    for f in TARGET_FIELDS:
        assert 0.0 <= f.positive_rate <= 1.0


def test_answer_column_override_for_irregular_header() -> None:
    # CUAD's one malformed header: '... - Answer' with a stray space.
    f = get_field("notice_to_terminate_renewal")
    assert f.cuad_answer_column == "Notice Period To Terminate Renewal- Answer"


def test_default_answer_column_derivation() -> None:
    f = get_field("governing_law")
    assert f.cuad_answer_column == "Governing Law-Answer"


def test_fields_by_type_counts() -> None:
    assert len(fields_by_type(FieldType.DATE)) == 3
    assert len(fields_by_type(FieldType.DURATION)) == 2
    assert len(fields_by_type(FieldType.ENTITY)) == 2
    assert len(fields_by_type(FieldType.CATEGORICAL)) == 1
    assert len(fields_by_type(FieldType.CLAUSE_PRESENCE)) == 8
