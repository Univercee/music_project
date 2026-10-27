"""Drafts, templates and the published draft schema: the parts of the editor with no I/O."""

from __future__ import annotations

import copy
import json
from typing import Any

import pytest
from pydantic import TypeAdapter

from app.authoring.drafts import KEY, TEXT, DraftError, empty_text, from_draft, to_draft
from app.authoring.openapi import draft_components
from app.authoring.templates import templates
from app.content.models import Lesson, Topic
from app.content.repository import (
    COURSE_PATH,
    ContentBundle,
    lesson_path,
    topic_path,
)
from app.exercises import registry
from app.exercises.types import GeneratorSpec
from app.main import create_app

LOCALES = ["en", "ru", "zh"]


def without_schema(document: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in document.items() if key != "$schema"}


def lesson_draft(bundle: ContentBundle, lesson_id: str) -> Any:
    topic_id = bundle.lesson_topic[lesson_id]
    return to_draft(
        bundle.documents[lesson_path(topic_id, lesson_id)],
        bundle.lessons[lesson_id],
        bundle.messages[f"lesson:{lesson_id}"],
        LOCALES,
    )


# ------------------------------------------------------------------------- drafts


def test_a_draft_inlines_every_translation(bundle: ContentBundle) -> None:
    draft = lesson_draft(bundle, "notes-on-the-staff")
    assert draft["title"] == {
        KEY: "title",
        TEXT: {"en": "Notes on the staff", "ru": "Ноты на нотном стане", "zh": "五线谱上的音符"},
    }
    block = draft["steps"][0]["blocks"][0]
    assert block["type"] == "markdown" and block["text"][KEY] == "staff.intro"
    assert block["text"][TEXT]["ru"].startswith("Музыку записывают")
    # Deep inside an exercise too: the options of a multiple-choice question.
    quiz = next(step for step in draft["steps"] if step["id"] == "g-line-question")
    assert quiz["exercise"]["data"]["options"][1]["text"][TEXT]["en"] == "The second line"
    # Music data and everything else is left exactly as authored.
    assert draft["steps"][0]["blocks"][1]["score"]["measures"][0][0] == {"keys": ["E4"], "dur": "q"}
    assert "$schema" not in draft


def test_every_document_of_the_course_survives_a_round_trip(bundle: ContentBundle) -> None:
    """Opening a document in the editor and saving it untouched changes nothing."""
    documents = [
        (COURSE_PATH, bundle.course, "course"),
        *((topic_path(t), topic, f"topic:{t}") for t, topic in bundle.topics.items()),
        *(
            (lesson_path(bundle.lesson_topic[k], k), lesson, f"lesson:{k}")
            for k, lesson in bundle.lessons.items()
        ),
    ]
    for path, model, bundle_id in documents:
        original = bundle.documents[path]
        draft = to_draft(original, model, bundle.messages[bundle_id], LOCALES)
        body, texts = from_draft(draft, LOCALES)
        assert body == without_schema(original), path
        assert texts == bundle.messages[bundle_id], path


def test_new_and_duplicated_texts_get_their_own_keys() -> None:
    draft = {
        "title": {KEY: "title", TEXT: {"en": "Staff", "ru": "Стан", "zh": "谱"}},
        "blocks": [
            {"text": {TEXT: {"en": "New", "ru": "Новый", "zh": "新"}}},  # just written
            {
                "text": {KEY: "title", TEXT: {"en": "Copy", "ru": "Копия", "zh": "副本"}}
            },  # duplicate
            {"text": {KEY: "t1", TEXT: {"en": "Taken", "ru": "Занят", "zh": "占用"}}},
            {"text": {KEY: "not a key!", TEXT: {"en": "Odd", "ru": "Странный", "zh": "怪"}}},
        ],
    }
    body, texts = from_draft(draft, LOCALES)
    keys = [body["title"], *(block["text"] for block in body["blocks"])]
    assert keys[0] == "title" and keys[3] == "t1"
    assert len(set(keys)) == 5  # no two texts share a key
    assert texts["ru"][keys[1]] == "Новый" and texts["ru"][keys[2]] == "Копия"
    assert set(texts["en"]) == set(texts["ru"]) == set(texts["zh"]) == set(keys)


def test_a_text_empty_everywhere_clears_the_field() -> None:
    body, texts = from_draft(
        {"caption": {KEY: "c", TEXT: {"en": " ", "ru": "", "zh": ""}}}, LOCALES
    )
    assert body == {"caption": None}
    assert texts == {"en": {}, "ru": {}, "zh": {}}


def test_a_missing_language_is_simply_absent() -> None:
    body, texts = from_draft({"title": {TEXT: {"en": "Staff", "ru": "", "zh": "谱"}}}, LOCALES)
    key = body["title"]
    assert texts == {"en": {key: "Staff"}, "ru": {}, "zh": {key: "谱"}}


def test_text_in_unknown_languages_is_dropped() -> None:
    _, texts = from_draft({"title": {TEXT: {"en": "Staff", "fr": "Portée"}}}, LOCALES)
    assert set(texts) == set(LOCALES)


def test_a_malformed_text_object_is_rejected() -> None:
    with pytest.raises(DraftError):
        from_draft({"title": {TEXT: "just a string"}}, LOCALES)


# ----------------------------------------------------------------------- templates


def fill(node: Any) -> Any:
    """What an author does with a template: write the texts."""
    if isinstance(node, dict):
        if TEXT in node:
            return {TEXT: {locale: f"text ({locale})" for locale in node[TEXT]}}
        return {key: fill(value) for key, value in node.items()}
    return [fill(item) for item in node] if isinstance(node, list) else node


def test_empty_text_has_a_slot_per_language() -> None:
    assert empty_text(LOCALES) == {TEXT: {"en": "", "ru": "", "zh": ""}}


def test_exercise_templates_are_valid_exercises() -> None:
    offered = templates(LOCALES)["exercises"]
    assert set(offered) == set(registry.EXERCISE_TYPES)
    for name, template in offered.items():
        body, _ = from_draft(fill(template), LOCALES)
        spec = registry.parse_spec(body)
        assert spec.type == name
        assert registry.grade(spec, registry.solution(spec)).correct, name


def test_generator_templates_generate() -> None:
    from random import Random

    adapter: TypeAdapter[Any] = TypeAdapter(GeneratorSpec)
    offered = templates(LOCALES)["generators"]
    with_generator = {n for n, plugin in registry.EXERCISE_TYPES.items() if plugin.generator_model}
    assert set(offered) == with_generator
    for name, template in offered.items():
        specs = registry.generate(adapter.validate_python(template), Random(1))
        assert len(specs) == template["count"], name


def test_lesson_and_topic_templates_validate_once_filled() -> None:
    offered = templates(LOCALES)
    lesson, _ = from_draft(fill({**offered["lesson"], "id": "new-lesson"}), LOCALES)
    topic, _ = from_draft(fill({**offered["topic"], "id": "new-topic"}), LOCALES)
    # Nothing is hidden one by one: who sees it is said for the course.
    assert not Lesson.model_validate(lesson).retired
    assert not Topic.model_validate(topic).retired
    assert Topic.model_validate(topic).lessons == []
    for step in ("theoryStep", "practiceStep"):
        body, _ = from_draft(fill(offered[step]), LOCALES)
        Lesson.model_validate({**lesson, "steps": [body]})
    for name, block in offered["blocks"].items():
        body, _ = from_draft(fill(block), LOCALES)
        step = {"id": "s", "kind": "theory", "blocks": [body]}
        assert Lesson.model_validate({**lesson, "steps": [step]}).steps[0].blocks[0].type == name  # type: ignore[union-attr]


def test_templates_are_independent_copies() -> None:
    first, second = templates(LOCALES), templates(LOCALES)
    first["lesson"]["title"][TEXT]["en"] = "changed"
    assert second["lesson"]["title"][TEXT]["en"] == ""


# ------------------------------------------------------------------ published schema


def test_draft_schema_replaces_keys_with_localized_text() -> None:
    components = draft_components()
    text_ref = {"$ref": "#/components/schemas/LocalizedText"}
    assert components["DraftLesson"]["properties"]["title"] == text_ref
    assert components["DraftMarkdownBlock"]["properties"]["text"] == text_ref
    assert text_ref in components["DraftNotationBlock"]["properties"]["caption"]["anyOf"]
    # Fields that are not text keep their schema.
    assert components["DraftAssessment"]["properties"]["includePractice"]["type"] == "boolean"
    assert "$schema" not in components["DraftLesson"]["properties"]
    dumped = json.dumps(components)
    assert "x-l10n" not in dumped and "#/$defs/" not in dumped


def test_api_document_links_draft_fields_to_their_schema() -> None:
    schemas = create_app().openapi()["components"]["schemas"]
    lesson_ref = {"$ref": "#/components/schemas/DraftLesson"}
    assert schemas["LessonDraftOut"]["properties"]["lesson"] == lesson_ref
    assert schemas["SaveLessonIn"]["properties"]["lesson"] == lesson_ref
    assert schemas["SaveTopicIn"]["properties"]["topic"] == {
        "$ref": "#/components/schemas/DraftTopic"
    }
    assert "LocalizedText" in schemas and "x-draft" not in json.dumps(schemas)


def test_real_drafts_fit_the_published_schema(bundle: ContentBundle) -> None:
    """Spot-check that what `to_draft` emits is what the schema promises the client."""
    components = draft_components()
    draft = lesson_draft(bundle, "rhythm-and-intervals")
    allowed = set(components["DraftLesson"]["properties"])
    assert set(draft) <= allowed
    for step in draft["steps"]:
        kind = "DraftTheoryStep" if step["kind"] == "theory" else "DraftPracticeStep"
        assert set(step) <= set(components[kind]["properties"]), step["id"]
    assert copy.deepcopy(draft) == draft  # plain JSON all the way down
