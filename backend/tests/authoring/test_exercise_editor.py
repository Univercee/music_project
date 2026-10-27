"""What the graphical exercise editor is built from: schemas with widget marks, and previews."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from pydantic import BaseModel

from app.authoring.preview import MAX_SAMPLES
from app.authoring.templates import EXERCISES, GENERATORS
from app.exercises.editor_schema import editor_schemas, widgets_used
from app.exercises.registry import EXERCISE_TYPES
from app.music.notation import PitchStr, RhythmValue, Score, Widget
from tests.conftest import new_client, register

API = "/api/v1"
STUDIO = f"{API}/authoring"
Headers = dict[str, str]

# Every kind of value an editor has a picker for. A new name here needs a widget
# in frontend/src/features/content-editor/schema-form/widgets.tsx (a test there says so).
KNOWN_WIDGETS = {
    "note",
    "interval",
    "key",
    "time",
    "rhythm-cell",
    "rhythm-value",
    "rhythm-palette",
    "score",
    "music-token",
    "option-id",
    "option-ids",
}


def resolve(schema: dict[str, Any], node: dict[str, Any]) -> dict[str, Any]:
    while "$ref" in node:
        node = schema["$defs"][node["$ref"].rsplit("/", 1)[-1]]
    return node


def field(schema: dict[str, Any], *path: str) -> dict[str, Any]:
    """The schema of a nested property, following references."""
    node = resolve(schema, schema)
    for name in path:
        node = resolve(schema, node["properties"][name])
    return node


# --------------------------------------------------------------------- the schemas


def test_every_type_has_a_schema_and_a_generator_schema_where_it_generates() -> None:
    schemas = editor_schemas()
    assert set(schemas) == set(EXERCISE_TYPES)
    for name, plugin in EXERCISE_TYPES.items():
        exercise = schemas[name]["exercise"]
        assert exercise is not None
        assert field(exercise, "type")["const"] == name
        generator = schemas[name]["generator"]
        assert (generator is None) == (plugin.generator_model is None)
        if generator is not None:
            assert field(generator, "type")["const"] == name
            assert "params" in generator["properties"] and "count" in generator["properties"]
    json.dumps(schemas)  # plain JSON all the way down


def test_the_schemas_use_only_widgets_the_editor_knows() -> None:
    assert widgets_used() == KNOWN_WIDGETS


def test_values_say_what_they_are_not_only_what_is_valid() -> None:
    schemas = editor_schemas()
    identify = schemas["note-identify"]["exercise"]
    assert identify is not None
    note = field(identify, "data", "note")
    assert note["x-widget"] == "note" and "pattern" in note

    generator = schemas["note-identify"]["generator"]
    assert generator is not None
    low, high = field(generator, "params", "range")["prefixItems"]
    assert low["x-widget"] == high["x-widget"] == "note"

    build = schemas["interval-build"]["exercise"]
    assert build is not None
    assert field(build, "data", "interval")["x-widget"] == "interval"

    dictation = schemas["melodic-dictation"]["exercise"]
    assert dictation is not None
    score = field(dictation, "data", "score")
    assert score["x-widget"] == "score"
    assert field(dictation, "data", "score", "key")["x-widget"] == "key"

    tap = schemas["rhythm-tap"]["exercise"]
    assert tap is not None
    assert field(tap, "data", "time")["x-widget"] == "time"
    pattern = field(tap, "data", "pattern")
    assert resolve(tap, pattern["items"])["x-widget"] == "rhythm-value"

    rhythm = schemas["rhythm-tap"]["generator"]
    assert rhythm is not None
    assert field(rhythm, "params", "cells")["items"]["x-widget"] == "rhythm-cell"


def test_a_choice_question_marks_its_texts_tokens_and_answers() -> None:
    choice = editor_schemas()["theory-choice"]["exercise"]
    assert choice is not None
    assert field(choice, "prompt")["x-l10n"] is True
    assert field(choice, "solution", "correct")["x-widget"] == "option-ids"
    option = resolve(choice, field(choice, "data", "options")["items"])
    text, music = option["properties"]["text"], option["properties"]["music"]
    assert text["anyOf"][0]["x-l10n"] is True
    assert music["anyOf"][0]["x-widget"] == "music-token"
    # Options are named by their place: their ids are made, not typed.
    assert option["properties"]["id"]["x-widget"] == "option-id"
    # What is shown or played with the question is one of two things, told apart by `kind`.
    stimulus = field(choice, "data")["properties"]["stimulus"]["anyOf"][0]
    assert stimulus["discriminator"]["propertyName"] == "kind"
    assert set(stimulus["discriminator"]["mapping"]) == {"notation", "audio"}


def test_a_mark_changes_the_schema_and_nothing_else() -> None:
    class Holder(BaseModel):
        note: PitchStr
        notes: list[PitchStr]

    schema = Holder.model_json_schema()
    assert schema["properties"]["note"]["x-widget"] == "note"
    assert schema["properties"]["notes"]["items"]["x-widget"] == "note"
    assert Holder(note="F#4", notes=["C4"]).note == "F#4"
    with pytest.raises(ValueError):
        Holder(note="H4", notes=[])
    assert Score.model_json_schema()["x-widget"] == "score"
    assert RhythmValue.model_json_schema()["x-widget"] == "rhythm-value"
    assert Widget("note") == Widget("note")


def test_every_template_has_only_fields_its_schema_describes() -> None:
    schemas = editor_schemas()
    for name, template in EXERCISES.items():
        exercise = schemas[name]["exercise"]
        assert exercise is not None
        assert set(template) <= set(exercise["properties"]), name
        data = field(exercise, "data")
        assert set(template["data"]) <= set(data["properties"]), name
    for name, template in GENERATORS.items():
        generator = schemas[name]["generator"]
        assert generator is not None, name
        params = field(generator, "params")
        assert set(template.get("params", {})) <= set(params["properties"]), name


# ------------------------------------------------------------------------- the API

pytestmark_db = pytest.mark.db


@pytest.fixture
async def teacher(app: FastAPI, client: httpx.AsyncClient) -> Headers:
    async with new_client(app) as browser:
        return await register(browser, "teacher@example.com", role="teacher")


@pytestmark_db
async def test_the_schemas_are_served_to_teachers(
    client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    served = await client.get(f"{STUDIO}/exercise-types", headers=teacher)
    assert served.status_code == 200
    body = served.json()
    assert body["types"] == json.loads(json.dumps(editor_schemas()))
    assert body["widgets"] == sorted(KNOWN_WIDGETS)
    assert (await client.get(f"{STUDIO}/exercise-types", headers=auth)).status_code == 403
    assert (await client.get(f"{STUDIO}/exercise-types")).status_code == 401


async def preview(
    client: httpx.AsyncClient, headers: Headers, item: dict[str, Any], **extra: Any
) -> httpx.Response:
    return await client.post(
        f"{STUDIO}/preview", headers=headers, json={"item": item, "locale": "en", **extra}
    )


CHOICE = {
    "exercise": {
        "type": "theory-choice",
        "prompt": {"$t": {"en": "Which sign raises a note?", "ru": "Какой знак повышает ноту?"}},
        "data": {
            "options": [
                {"id": "sharp", "text": {"$t": {"en": "The sharp", "ru": "Диез"}}},
                {"id": "flat", "text": {"$t": {"en": "The flat", "ru": ""}}},
                {"id": "third", "music": "interval:M3"},
            ]
        },
        "solution": {"correct": ["sharp"]},
    }
}


@pytestmark_db
async def test_an_exercise_is_previewed_as_a_learner_would_see_it(
    client: httpx.AsyncClient, teacher: Headers
) -> None:
    response = await preview(client, teacher, CHOICE)
    assert response.status_code == 200, response.text
    [item] = response.json()["items"]
    exercise = item["exercise"]
    assert exercise["type"] == "theory-choice"
    assert exercise["prompt"]["text"] == "Which sign raises a note?"
    assert exercise["response"]["options"] == [
        {"id": "sharp", "text": "The sharp", "music": None},
        {"id": "flat", "text": "The flat", "music": None},
        {"id": "third", "text": None, "music": "interval:M3"},
    ]
    # The answer travels beside the exercise, never inside it.
    assert item["solution"] == {"kind": "choice", "selected": ["sharp"]}
    assert "solution" not in exercise and "correct" not in json.dumps(exercise)


@pytestmark_db
async def test_a_preview_speaks_the_language_asked_for_and_falls_back_like_a_lesson(
    client: httpx.AsyncClient, teacher: Headers
) -> None:
    russian = await preview(client, teacher, CHOICE, locale="ru", defaultLocale="en")
    exercise = russian.json()["items"][0]["exercise"]
    assert exercise["prompt"]["text"] == "Какой знак повышает ноту?"
    # A text not written in Russian yet is shown in the main language of the content.
    assert [option["text"] for option in exercise["response"]["options"]] == [
        "Диез",
        "The flat",
        None,
    ]


@pytestmark_db
async def test_every_template_can_be_previewed(client: httpx.AsyncClient, teacher: Headers) -> None:
    for name, template in EXERCISES.items():
        response = await preview(client, teacher, {"exercise": template})
        assert response.status_code == 200, (name, response.text)
        assert response.json()["items"][0]["exercise"]["type"] == name
    for name, template in GENERATORS.items():
        response = await preview(client, teacher, {"generator": template})
        assert response.status_code == 200, (name, response.text)
        items = response.json()["items"]
        assert 1 <= len(items) <= MAX_SAMPLES
        assert all(item["exercise"]["type"] == name for item in items)


@pytestmark_db
async def test_a_generator_deals_a_few_samples_and_the_seed_varies_them(
    client: httpx.AsyncClient, teacher: Headers
) -> None:
    generator = {
        "generator": {
            "type": "note-identify",
            "count": 10,
            "params": {"range": ["C4", "C6"], "accidentals": True},
        }
    }
    first = (await preview(client, teacher, generator, seed=1)).json()["items"]
    again = (await preview(client, teacher, generator, seed=1)).json()["items"]
    other = (await preview(client, teacher, generator, seed=2)).json()["items"]
    assert len(first) == MAX_SAMPLES  # a sample, not all ten
    assert first == again  # the same seed deals the same exercises
    assert first != other
    one = {"generator": {"type": "note-identify", "count": 1, "params": {}}}
    assert len((await preview(client, teacher, one)).json()["items"]) == 1


@pytestmark_db
@pytest.mark.parametrize(
    ("item", "where", "message"),
    [
        ({"exercise": {"type": "note-identify", "data": {"note": "H4"}}}, "note", "pattern"),
        ({"exercise": {"type": "no-such-type", "data": {}}}, "exercise", "tag"),
        ({}, "", "exactly one"),
        (
            {"exercise": EXERCISES["note-place"], "generator": GENERATORS["note-place"]},
            "",
            "exactly one",
        ),
        (
            {"exercise": {**CHOICE["exercise"], "prompt": {"$t": "not a map"}}},
            "item",
            "must map languages",
        ),
        (
            # A whole note cannot fill a measure of three quarters: nothing can be dealt.
            {"generator": {"type": "rhythm-tap", "params": {"time": "3/4", "cells": ["w"]}}},
            "params",
            "cannot fill",
        ),
    ],
)
async def test_a_draft_that_cannot_be_shown_says_why(
    item: dict[str, Any], where: str, message: str, client: httpx.AsyncClient, teacher: Headers
) -> None:
    response = await preview(client, teacher, item)
    assert response.status_code == 422, response.text
    error = response.json()["error"]
    assert error["code"] == "content_invalid"
    problems = error["details"]["problems"]
    assert any(where in problem["where"] and message in problem["message"] for problem in problems)


@pytestmark_db
async def test_a_question_without_its_text_in_any_language_is_not_previewed_as_if_it_had_one(
    client: httpx.AsyncClient, teacher: Headers
) -> None:
    empty = {"exercise": {**CHOICE["exercise"], "prompt": {"$t": {"en": " ", "ru": ""}}}}
    response = await preview(client, teacher, empty)
    # theory-choice needs its question: an empty one is a problem, not a blank heading.
    assert response.status_code == 422
    # Where the wording is optional, the default one of the type is used.
    optional = {"exercise": {**EXERCISES["note-identify"], "prompt": {"$t": {"en": ""}}}}
    shown = await preview(client, teacher, optional)
    assert shown.status_code == 200
    assert shown.json()["items"][0]["exercise"]["prompt"]["text"] is None


@pytestmark_db
async def test_previews_are_for_teachers_and_save_nothing(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    assert (await preview(client, auth, CHOICE)).status_code == 403
    assert (
        await client.post(f"{STUDIO}/preview", json={"item": CHOICE, "locale": "en"})
    ).status_code == 401
    assert (await preview(client, teacher, CHOICE)).status_code == 200
    studio = (await client.get(STUDIO, headers=teacher)).json()
    assert (studio["courses"], studio["lessons"]) == ([], [])
    assert (await preview(client, teacher, CHOICE, seed=-1)).status_code == 422
    assert (await preview(client, teacher, CHOICE, locale="")).status_code == 422
