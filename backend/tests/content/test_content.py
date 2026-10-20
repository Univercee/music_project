"""The repository's own content must be releasable, and the validator must catch mistakes."""

from __future__ import annotations

import dataclasses
import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from app.content.models import Lesson
from app.content.repository import ContentBundle, ContentError, FsContentRepository
from app.content.service import CourseContent
from app.content.validation import (
    build_manifest,
    check_manifest,
    find_problems,
    iter_l10n_keys,
    validate_bundle,
)
from app.core.config import Settings
from app.core.errors import NotFoundError
from scripts.export_schemas import documents

LESSON = Path("topics/notation-basics/lessons/notes-on-the-staff")


def test_repository_content_is_valid(bundle: ContentBundle) -> None:
    assert validate_bundle(bundle) == []


def test_manifest_lock_is_current(bundle: ContentBundle, settings: Settings) -> None:
    locked = json.loads((settings.content_dir / "manifest.lock.json").read_text("utf-8"))
    assert check_manifest(build_manifest(bundle), locked) == []


def test_exported_schemas_are_current(settings: Settings) -> None:
    """Fails when models changed without rerunning `python -m scripts.export_schemas`."""
    for path, document in documents(settings.content_dir).items():
        expected = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
        assert path.read_text("utf-8") == expected, f"{path.name} is out of date"


def test_demo_content_uses_every_exercise_type(bundle: ContentBundle) -> None:
    from app.exercises.registry import EXERCISE_TYPES

    used: set[str] = set()
    for lesson in bundle.lessons.values():
        sources = [s for s in lesson.steps if s.kind == "practice"] + lesson.test.items
        for source in sources:
            item = source.exercise or source.generator  # type: ignore[union-attr]
            assert item is not None
            used.add(item.type)
    assert used == set(EXERCISE_TYPES)


# ------------------------------------------------------------------ the validator


@pytest.fixture
def content_copy(settings: Settings, tmp_path: Path) -> Path:
    target = tmp_path / "content"
    shutil.copytree(settings.content_dir, target)
    return target


def edit_json(path: Path, change: Any) -> None:
    data = json.loads(path.read_text("utf-8"))
    change(data)
    path.write_text(json.dumps(data, ensure_ascii=False), "utf-8")


def problems_in(root: Path) -> list[str]:
    return validate_bundle(FsContentRepository(root).load())


def test_detects_a_missing_translation(content_copy: Path) -> None:
    edit_json(content_copy / LESSON / "i18n/zh.json", lambda data: data.pop("staff.intro"))
    assert any(
        "[zh]: missing translation for 'staff.intro'" in problem
        for problem in problems_in(content_copy)
    )


def test_detects_an_unknown_music_token(content_copy: Path) -> None:
    def break_token(data: dict[str, str]) -> None:
        data["staff.intro"] += " {{interval:M5}}"

    edit_json(content_copy / LESSON / "i18n/en.json", break_token)
    assert any("invalid interval" in problem for problem in problems_in(content_copy))


def test_rejects_a_typo_in_a_field_name(content_copy: Path) -> None:
    def add_typo(data: dict[str, Any]) -> None:
        data["estimatedMinuts"] = 50

    edit_json(content_copy / LESSON / "lesson.json", add_typo)
    with pytest.raises(ContentError, match="estimatedMinuts"):
        FsContentRepository(content_copy).load()


def test_rejects_an_unanswerable_exercise(content_copy: Path) -> None:
    def break_solution(data: dict[str, Any]) -> None:
        quiz = next(step for step in data["steps"] if step["id"] == "g-line-question")
        quiz["exercise"]["solution"]["correct"] = ["fifth"]

    edit_json(content_copy / LESSON / "lesson.json", break_solution)
    with pytest.raises(ContentError, match="unknown option"):
        FsContentRepository(content_copy).load()


def test_a_missing_translation_is_a_warning_only_for_editing_and_only_off_the_default(
    content_copy: Path,
) -> None:
    edit_json(content_copy / LESSON / "i18n/zh.json", lambda data: data.pop("staff.intro"))
    edit_json(content_copy / LESSON / "i18n/en.json", lambda data: data.pop("staff.tip"))
    loaded = FsContentRepository(content_copy).load()

    strict = {str(p): p.severity for p in find_problems(loaded)}
    lenient = {str(p): p.severity for p in find_problems(loaded, lenient_translations=True)}
    zh = "lesson:notes-on-the-staff [zh]: missing translation for 'staff.intro'"
    en = "lesson:notes-on-the-staff [en]: missing translation for 'staff.tip'"
    assert strict == {zh: "error", en: "error"}  # a release needs every translation
    assert lenient == {zh: "warning", en: "error"}  # the default language is the fallback
    assert validate_bundle(loaded) == [en, zh]


def test_checks_can_be_limited_to_the_documents_that_changed(content_copy: Path) -> None:
    edit_json(content_copy / LESSON / "i18n/zh.json", lambda data: data.pop("staff.intro"))
    loaded = FsContentRepository(content_copy).load()
    assert find_problems(loaded, owners={"lesson:rhythm-and-intervals", "course"}) == []
    assert len(find_problems(loaded, owners={"lesson:notes-on-the-staff"})) == 1


def test_a_topic_shown_to_learners_needs_a_lesson(content_copy: Path) -> None:
    lessons = content_copy / "topics/notation-basics/lessons"
    for name in ("notes-on-the-staff", "rhythm-and-intervals"):
        edit_json(lessons / name / "lesson.json", lambda data: data.update(retired=True))
    assert problems_in(content_copy) == [
        "topic:notation-basics: a topic shown to learners needs at least one lesson"
    ]
    # Hiding the topic as well is fine: this is how a topic under construction looks.
    edit_json(
        content_copy / "topics/notation-basics/topic.json", lambda data: data.update(retired=True)
    )
    assert problems_in(content_copy) == []


def test_manifest_protects_ids(bundle: ContentBundle) -> None:
    locked = build_manifest(bundle)
    assert {"notation-basics"} <= set(locked["topics"])
    assert {"notes-on-the-staff", "rhythm-and-intervals"} <= set(locked["lessons"])

    without_lesson = {
        **locked,
        "lessons": [x for x in locked["lessons"] if x != "notes-on-the-staff"],
    }
    assert check_manifest(without_lesson, locked) == [
        "lesson 'notes-on-the-staff' was removed; set `retired` instead of deleting it"
    ]
    without_topic = {**locked, "topics": [x for x in locked["topics"] if x != "notation-basics"]}
    assert check_manifest(without_topic, locked) == [
        "topic 'notation-basics' was removed; set `retired` instead of deleting it"
    ]

    with_new_lesson = {**locked, "lessons": [*locked["lessons"], "scales"]}
    assert "--update-manifest" in check_manifest(with_new_lesson, locked)[0]


def test_steps_of_a_lesson_are_not_locked(bundle: ContentBundle) -> None:
    # Nothing saved refers to a step by id, so an author may remove or rename one.
    lesson = bundle.lessons["notes-on-the-staff"]
    rewritten = lesson.model_copy(update={"steps": lesson.steps[1:]})
    lessons = {**bundle.lessons, lesson.id: rewritten}
    assert build_manifest(dataclasses.replace(bundle, lessons=lessons)) == build_manifest(bundle)


def test_l10n_keys_are_found_in_nested_models() -> None:
    lesson = Lesson.model_validate(
        {
            "id": "x",
            "title": "t",
            "steps": [
                {
                    "id": "a",
                    "kind": "theory",
                    "title": "a.title",
                    "blocks": [{"type": "markdown", "text": "a.text"}],
                }
            ],
            "test": {
                "items": [
                    {
                        "exercise": {
                            "type": "theory-choice",
                            "prompt": "q.prompt",
                            "data": {
                                "options": [
                                    {"id": "1", "text": "q.one"},
                                    {"id": "2", "music": "note:C4"},
                                ]
                            },
                            "solution": {"correct": ["1"]},
                        }
                    }
                ]
            },
        }
    )
    assert sorted(iter_l10n_keys(lesson)) == ["a.text", "a.title", "q.one", "q.prompt", "t"]


# -------------------------------------------------------------------- the service


def test_locale_resolution(bundle: ContentBundle) -> None:
    content = CourseContent(bundle)
    assert content.resolve_locale("ru") == "ru"
    assert content.resolve_locale("zh-CN") == "zh"
    assert content.resolve_locale("fr") == "en"
    assert content.resolve_locale(None) == "en"


def test_lesson_projection_is_localized_and_hides_exercises(bundle: ContentBundle) -> None:
    # A course is spoken to in addresses. This one is stored nowhere, so its own is the
    # id its document gives it; in the application it is `author/course`.
    content = CourseContent(bundle)
    lesson = content.lesson_out("solfeggio-basics/notes-on-the-staff", "ru")
    assert lesson.title == "Ноты на нотном стане"
    assert (lesson.id, lesson.course_id) == (
        "solfeggio-basics/notes-on-the-staff",
        "solfeggio-basics",
    )
    assert lesson.topic_id == "solfeggio-basics/notation-basics"
    stored = CourseContent(bundle, "anna/solfeggio-basics")
    assert stored.lesson_out("anna/solfeggio-basics/notes-on-the-staff", "ru").title == lesson.title
    assert stored.course_out("en").topics[0].id == "anna/solfeggio-basics/notation-basics"
    # An address of another course names nothing here, whatever its last part.
    for foreign in ("notes-on-the-staff", "boris/solfeggio-basics/notes-on-the-staff"):
        with pytest.raises(NotFoundError):
            stored.lesson_out(foreign, "en")
    payload = lesson.model_dump_json(by_alias=True)
    assert "solution" not in payload and "generator" not in payload
    practice = next(step for step in lesson.steps if step.id == "read-notes")
    assert practice.kind == "practice" and practice.item_count == 6
    with pytest.raises(NotFoundError):
        content.lesson_out("solfeggio-basics/no-such-lesson", "en")


def test_a_retired_lesson_leaves_the_course_but_stays_loadable(content_copy: Path) -> None:
    lesson_file = content_copy / "topics/notation-basics/lessons/rhythm-and-intervals/lesson.json"
    edit_json(lesson_file, lambda data: data.update(retired=True))
    content = CourseContent(FsContentRepository(content_copy).load())

    listed = [lesson.id for topic in content.course_out("en").topics for lesson in topic.lessons]
    assert listed == ["solfeggio-basics/notes-on-the-staff"]
    # Unlocking no longer waits for it...
    assert content.structure().topics[0].lessons == ("solfeggio-basics/notes-on-the-staff",)
    # ...but attempts and progress that refer to it still resolve.
    retired = "solfeggio-basics/rhythm-and-intervals"
    assert content.lesson_out(retired, "en").id == retired


def test_translation_falls_back_to_the_default_locale(bundle: ContentBundle) -> None:
    content = CourseContent(bundle)
    del bundle.messages["course"]["zh"]["title"]
    try:
        assert content.translator("course", "zh")("title") == "Solfeggio: the basics"
        assert content.translator("course", "zh")("no.such.key") == "no.such.key"
    finally:
        bundle.messages["course"]["zh"]["title"] = "视唱练耳基础"
