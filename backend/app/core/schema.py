"""Shared building blocks for JSON-facing models."""

from __future__ import annotations

from typing import Annotated, Any, get_args, get_origin

from pydantic import BaseModel, ConfigDict, GetJsonSchemaHandler, StringConstraints
from pydantic.alias_generators import to_camel
from pydantic.fields import FieldInfo
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import CoreSchema


class CamelModel(BaseModel):
    """camelCase on the wire (content JSON and API), snake_case in Python.

    Unknown fields are rejected so that a typo in content fails validation
    instead of being silently ignored.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class L10nMarker:
    """Marks a string field as a key into the i18n bundle rather than literal text.

    The mark is carried into the JSON Schema as `x-l10n`, which lets tools (the
    content editor's API schema, for one) tell translatable fields from plain strings.
    """

    def __get_pydantic_json_schema__(
        self, core_schema: CoreSchema, handler: GetJsonSchemaHandler
    ) -> JsonSchemaValue:
        schema = handler(core_schema)
        schema["x-l10n"] = True
        return schema


def _mentions_l10n(annotation: Any) -> bool:
    if get_origin(annotation) is Annotated:
        base, *metadata = get_args(annotation)
        return any(isinstance(item, L10nMarker) for item in metadata) or _mentions_l10n(base)
    return any(_mentions_l10n(arg) for arg in get_args(annotation))


def is_l10n_field(field: FieldInfo) -> bool:
    """Whether a model field holds an i18n key (directly or as `L10nKey | None`)."""
    return any(isinstance(item, L10nMarker) for item in field.metadata) or _mentions_l10n(
        field.annotation
    )


# A key such as "s1.intro". The text itself lives in i18n/<locale>.json next to the content file.
L10nKey = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.-]+$"), L10nMarker()]

SLUG_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"
Slug = Annotated[str, StringConstraints(pattern=SLUG_PATTERN, max_length=64)]
