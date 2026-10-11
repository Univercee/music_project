"""What an editor needs to build a form for each exercise type, without knowing the types.

For every type: the JSON Schema of an authored exercise and, where the type has
one, of its generator. The schemas come straight from the models, so a new type,
or a new field of an old one, reaches the editor with no code written for it.
Fields carry `x-widget` (see `music.notation.Widget`) where a plain input would
not do, and `x-l10n` where the value is a translatable text.
"""

from __future__ import annotations

from typing import Any

from app.exercises.registry import EXERCISE_TYPES

Json = dict[str, Any]


def editor_schemas() -> dict[str, dict[str, Json | None]]:
    """type name -> {"exercise": schema, "generator": schema or None}"""
    return {
        name: {
            "exercise": plugin.spec_model.model_json_schema(by_alias=True),
            "generator": (
                plugin.generator_model.model_json_schema(by_alias=True)
                if plugin.generator_model is not None
                else None
            ),
        }
        for name, plugin in EXERCISE_TYPES.items()
    }


def widgets_used(schemas: dict[str, dict[str, Json | None]] | None = None) -> set[str]:
    """Every `x-widget` name any type asks for: what an editor has to know."""
    found: set[str] = set()

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            name = node.get("x-widget")
            if isinstance(name, str):
                found.add(name)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(schemas if schemas is not None else editor_schemas())
    return found
