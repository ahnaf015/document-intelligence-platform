"""Schema package: the target-field registry and (later) Pydantic extraction models."""

from docintel.schema.fields import (
    TARGET_FIELDS,
    FieldSpec,
    FieldType,
    fields_by_type,
    get_field,
)

__all__ = [
    "TARGET_FIELDS",
    "FieldSpec",
    "FieldType",
    "fields_by_type",
    "get_field",
]
