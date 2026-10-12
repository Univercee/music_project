"""Drafts: content documents in the shape an editor works with.

Stored documents keep text out of the structure: a field holds a key, and the text
lives in one file per language. That is right for storage and wrong for editing,
where an author wants to see and change the three translations of a title in place.

A draft is the same document with every key replaced by

    {"$key": "staff.intro", "$t": {"en": "...", "ru": "...", "zh": "..."}}

`to_draft` produces it, `from_draft` turns it back into a document plus its
translation files. The pair is lossless. Keys are kept across a round trip, so a
text that did not change keeps its key; attempts already in progress refer to keys.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel

from app.core.schema import is_l10n_field

TEXT = "$t"
KEY = "$key"
_KEY_RE = re.compile(r"^[A-Za-z0-9_.-]+$")

# locale -> key -> text: the translations belonging to one document.
Texts = dict[str, dict[str, str]]


class DraftError(ValueError):
    """The draft is not shaped like one."""


def empty_text(locales: Sequence[str]) -> dict[str, Any]:
    """A translatable field with nothing written yet."""
    return {TEXT: dict.fromkeys(locales, "")}


def to_draft(document: Any, model: Any, texts: Texts, locales: Sequence[str]) -> Any:
    """Inline the translations into a stored document.

    `document` is the raw JSON and `model` the same thing parsed. They are walked
    together: the raw side keeps exactly what the author wrote (no defaults are added,
    so nothing changes for a field nobody touched), the parsed side tells which
    strings are keys.
    """
    if isinstance(document, dict) and isinstance(model, BaseModel):
        fields = type(model).model_fields
        by_name = {field.alias or name: name for name, field in fields.items()} | {
            name: name for name in fields
        }
        draft: dict[str, Any] = {}
        for key, value in document.items():
            name = by_name.get(key)
            if key == "$schema" or name is None:
                continue  # an editor hint in files; it has no place in a draft
            if isinstance(value, str) and is_l10n_field(fields[name]):
                draft[key] = {
                    KEY: value,
                    TEXT: {locale: texts.get(locale, {}).get(value, "") for locale in locales},
                }
            else:
                draft[key] = to_draft(value, getattr(model, name), texts, locales)
        return draft
    if isinstance(document, list) and isinstance(model, list | tuple):
        return [
            to_draft(item, parsed, texts, locales)
            for item, parsed in zip(document, model, strict=True)
        ]
    return document


def text_of(node: Any, default_locale: str) -> str:
    """What a translatable field of a draft says, in the main language or, failing
    that, in any: what a new thing is named after."""
    values = node.get(TEXT) if isinstance(node, dict) else None
    if not isinstance(values, dict):
        return ""
    written = [text for text in values.values() if isinstance(text, str) and text.strip()]
    main = values.get(default_locale)
    return (main if isinstance(main, str) and main.strip() else (written or [""])[0]).strip()


def _declared_keys(node: Any) -> set[str]:
    if isinstance(node, dict):
        own = {node[KEY]} if TEXT in node and isinstance(node.get(KEY), str) else set()
        return own.union(*(_declared_keys(value) for value in node.values()))
    if isinstance(node, list):
        return set().union(*(_declared_keys(value) for value in node))
    return set()


def from_draft(draft: Any, locales: Sequence[str]) -> tuple[Any, Texts]:
    """Split a draft into the document to store and its translations per language.

    A text keeps its `$key` when it has a usable one that no earlier text in the
    draft claimed; otherwise (new text, duplicated block) it gets a fresh key. A text
    empty in every language becomes null, which clears an optional field and fails
    validation for a required one.
    """
    texts: Texts = {locale: {} for locale in locales}
    reserved = _declared_keys(draft)
    used: set[str] = set()
    counter = itertools.count(1)

    def fresh_key() -> str:
        while True:
            key = f"t{next(counter)}"
            if key not in reserved and key not in used:
                return key

    def convert(node: Any) -> Any:
        if isinstance(node, list):
            return [convert(item) for item in node]
        if not isinstance(node, dict):
            return node
        if TEXT not in node:
            return {key: convert(value) for key, value in node.items()}

        values = node[TEXT]
        if not isinstance(values, dict):
            raise DraftError(f"{TEXT} must map languages to text")
        written = {
            locale: values[locale]
            for locale in locales
            if isinstance(values.get(locale), str) and values[locale].strip()
        }
        if not written:
            return None
        key = node.get(KEY)
        if not isinstance(key, str) or not _KEY_RE.match(key) or key in used:
            key = fresh_key()
        used.add(key)
        for locale, text in written.items():
            texts[locale][key] = text
        return key

    return convert(draft), texts
