"""Publishes the shape of drafts in the OpenAPI document.

A draft is a content document whose translatable fields hold text objects instead
of keys. Rather than describe that by hand, its schema is derived from the content
models: every field the models mark as translatable (`x-l10n`) becomes a
`LocalizedText`. A change to a content model therefore reaches the editor's types
on the next `export_schemas`, and a mismatch fails the client's type check.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel

from app.content.models import Course, Lesson, Topic

_PREFIX = "Draft"
_REF = "#/components/schemas/"

LOCALIZED_TEXT: dict[str, Any] = {
    "title": "LocalizedText",
    "description": "A translatable text: one entry per language. `$key` identifies the "
    "text across saves and is absent for a text that has just been written.",
    "type": "object",
    "required": ["$t"],
    "properties": {
        "$key": {"type": "string"},
        "$t": {"type": "object", "additionalProperties": {"type": "string"}},
    },
}


def _localize(node: Any) -> Any:
    if isinstance(node, list):
        return [_localize(item) for item in node]
    if not isinstance(node, dict):
        return node
    if node.get("x-l10n"):
        return {"$ref": f"{_REF}LocalizedText"}
    # A draft holds what the author wrote and nothing more, so a field with a default
    # may be absent. Dropping `default` makes generated client types say so (optional);
    # with it, generators assume the server always fills the field in.
    return {key: _localize(value) for key, value in node.items() if key != "default"}


def draft_components() -> dict[str, Any]:
    """Schema components for the draft form of every content model."""
    components: dict[str, Any] = {"LocalizedText": LOCALIZED_TEXT}
    roots: tuple[type[BaseModel], ...] = (Course, Topic, Lesson)
    for model in roots:
        schema = model.model_json_schema(by_alias=True, ref_template=f"{_REF}{_PREFIX}{{model}}")
        definitions = schema.pop("$defs", {})
        definitions[model.__name__] = schema
        for name, definition in definitions.items():
            # "$schema" is an editor hint in files; drafts never carry it.
            definition.get("properties", {}).pop("$schema", None)
            components[f"{_PREFIX}{name}"] = _localize(definition)
    return components


def _link_drafts(node: Any) -> Any:
    """Replace every field tagged `x-draft` with a reference to that draft schema."""
    if isinstance(node, list):
        return [_link_drafts(item) for item in node]
    if not isinstance(node, dict):
        return node
    if "x-draft" in node:
        return {"$ref": f"{_REF}{_PREFIX}{node['x-draft']}"}
    return {key: _link_drafts(value) for key, value in node.items()}


def install_draft_schemas(app: FastAPI) -> None:
    generate = app.openapi

    def openapi() -> dict[str, Any]:
        if app.openapi_schema is None:
            schema = _link_drafts(generate())
            schema["components"]["schemas"].update(draft_components())
            app.openapi_schema = schema
        return app.openapi_schema

    app.openapi = openapi  # type: ignore[method-assign]
