"""A lesson's test or a topic's check that takes in the practice of its lessons, and
topics that have no lesson to show yet."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from random import Random
from typing import Any

import pytest
from pydantic import ValidationError

from app.attempts.builder import build_snapshot, plan_for
from app.content.models import Assessment, PracticeStep, practice_count
from app.content.repository import FsContentRepository
from app.content.service import CourseContent
from app.content.validation import validate_bundle
from app.core.config import Settings

TOPIC = "topics/notation-basics"
LESSON = f"{TOPIC}/lessons/notes-on-the-staff"


@pytest.fixture
def content_copy(settings: Settings, tmp_path: Path) -> Path:
    target = tmp_path / "content"
    shutil.copytree(settings.content_dir, target)
    return target


def edit_json(path: Path, change: Any) -> None:
    data = json.loads(path.read_text("utf-8"))
    change(data)
    path.write_text(json.dumps(data, ensure_ascii=False), "utf-8")


def course(root: Path) -> CourseContent:
    return CourseContent(FsContentRepository(root).load())


def test_an_assessment_needs_exercises_of_its_own_or_practice_to_take_in() -> None:
    with pytest.raises(ValidationError, match="includePractice"):
        Assessment.model_validate({"items": []})
    assert Assessment.model_validate({"items": [], "includePractice": True}).item_count() == 0


def test_a_lesson_test_can_be_made_of_the_lesson_practice(content_copy: Path) -> None:
    edit_json(
        content_copy / LESSON / "lesson.json",
        lambda data: data["test"].update(items=[], includePractice=True),
    )
    problems = validate_bundle(FsContentRepository(content_copy).load())
    # The texts of the items taken out are left over; nothing else is wrong.
    assert [p for p in problems if "unused key" not in p] == []

    content = course(content_copy)
    lesson_id = f"{content.id}/notes-on-the-staff"
    lesson = content.lesson(lesson_id)
    practice = [step for step in lesson.steps if isinstance(step, PracticeStep)]
    plan = plan_for(content, "lesson_test", lesson_id)
    assert [source for _, source in plan.sources] == practice
    # Learners are told how many exercises there are, the practice's included.
    assert content.lesson_out(lesson_id, "en").test.item_count == practice_count([lesson])

    snapshot = build_snapshot(content, plan, Random(0))
    assert len(snapshot.items) == practice_count([lesson])
    # The lesson's own texts: nothing renamed.
    question = next(step for step in practice if step.exercise is not None)
    assert question.exercise is not None
    key = question.exercise.prompt
    assert snapshot.texts["en"][key] == content.messages(f"lesson:{lesson_id}")["en"][key]


def test_a_topic_check_takes_in_the_practice_of_its_lessons_with_their_texts(
    content_copy: Path,
) -> None:
    edit_json(
        content_copy / TOPIC / "topic.json", lambda data: data["check"].update(includePractice=True)
    )
    content = course(content_copy)
    topic_id = f"{content.id}/notation-basics"
    topic = content.topic(topic_id)
    lessons = [content.lesson(f"{content.id}/{slug}") for slug in topic.lessons]

    plan = plan_for(content, "topic_check", topic_id)
    own = [source for bundle, source in plan.sources if bundle == f"topic:{topic_id}"]
    taken = [bundle for bundle, _ in plan.sources if bundle != f"topic:{topic_id}"]
    assert own == topic.check.items
    assert len(taken) == sum(
        isinstance(step, PracticeStep) for lesson in lessons for step in lesson.steps
    )
    course_out = content.course_out("en")
    check = next(t for t in course_out.topics if t.id == topic_id).check
    assert check.item_count == topic.check.item_count() + practice_count(lessons)

    snapshot = build_snapshot(content, plan, Random(0))
    # A lesson's keys may be named like the topic's: they come with the lesson's name.
    lesson_id = f"{content.id}/notes-on-the-staff"
    question = next(
        step
        for step in content.lesson(lesson_id).steps
        if isinstance(step, PracticeStep) and step.exercise is not None
    )
    assert question.exercise is not None
    renamed = f"from.notes-on-the-staff.{question.exercise.prompt}"
    assert any(item.get("prompt") == renamed for item in snapshot.items)
    original = content.messages(f"lesson:{lesson_id}")["ru"][question.exercise.prompt]
    assert snapshot.texts["ru"][renamed] == original


def test_a_test_with_nothing_to_take_in_is_refused(content_copy: Path) -> None:
    def theory_only(data: dict[str, Any]) -> None:
        data["steps"] = [step for step in data["steps"] if step["kind"] == "theory"]
        data["test"].update(items=[], includePractice=True)

    edit_json(content_copy / LESSON / "lesson.json", theory_only)
    problems = validate_bundle(FsContentRepository(content_copy).load())
    assert (
        "lesson:notes-on-the-staff: the test has no exercises: add some, "
        "or practice for it to include"
    ) in problems


def test_a_topic_with_no_lesson_to_show_is_fine_and_not_shown(content_copy: Path) -> None:
    lessons = content_copy / TOPIC / "lessons"
    for name in ("notes-on-the-staff", "rhythm-and-intervals"):
        edit_json(lessons / name / "lesson.json", lambda data: data.update(retired=True))
    assert validate_bundle(FsContentRepository(content_copy).load()) == []
    content = course(content_copy)
    shown = [topic.id for topic in content.structure().topics]
    assert f"{content.id}/notation-basics" not in shown
    # The editor still has it, with what it holds.
    assert f"{content.id}/notation-basics" in [
        topic.id for topic in content.structure(include_retired=True).topics
    ]
