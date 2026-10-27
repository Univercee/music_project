"""Turns a piece of content (practice step, lesson test, topic check) into attempt items."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from random import Random
from typing import Any

from app.content.models import ItemSource, PracticeStep
from app.content.service import CourseContent, Scope
from app.content.validation import iter_l10n_keys, map_l10n_keys
from app.core.errors import NotFoundError
from app.exercises import registry
from app.exercises.types import ExerciseSpecModel


@dataclass(frozen=True, slots=True)
class AssessmentPlan:
    # Which i18n bundle holds the prompts of these items.
    bundle_id: str
    feedback: str
    pass_score: float
    shuffle: bool
    # Each source with the bundle its texts are in: the practice a topic's check takes in
    # has its texts in the lessons.
    sources: Sequence[tuple[str, ItemSource]]


def practice_target(target_id: str) -> tuple[str, str]:
    """A practice target is a step of a lesson: the lesson's address, then the step."""
    lesson_id, _, step_id = target_id.rpartition("/")
    return lesson_id, step_id


def lesson_id_of(kind: str, target_id: str) -> str:
    """The lesson a practice or a lesson test belongs to."""
    return practice_target(target_id)[0] if kind == "practice" else target_id


def bundle_id_for(kind: str, target_id: str) -> str:
    if kind == "topic_check":
        return f"topic:{target_id}"
    return f"lesson:{lesson_id_of(kind, target_id)}"


def plan_for(content: Scope, kind: str, target_id: str) -> AssessmentPlan:
    bundle_id = bundle_id_for(kind, target_id)
    if kind == "practice":
        lesson_id, step_id = practice_target(target_id)
        step = content.lesson(lesson_id).step(step_id)
        if not isinstance(step, PracticeStep):
            raise NotFoundError(f"unknown practice step: {target_id}", code="step_not_found")
        # Practice is not graded as a whole; every answer is marked at once.
        return AssessmentPlan(bundle_id, "immediate", 1.0, False, [(bundle_id, step)])
    if kind == "topic_check":
        assessment = content.topic(target_id).check
        practice_of = _lessons_of(content, target_id)
    else:
        assessment = content.lesson(target_id).test
        practice_of = [target_id]
    sources: list[tuple[str, ItemSource]] = [(bundle_id, item) for item in assessment.items]
    if assessment.include_practice:
        # The practice as the lessons have it now: an edit there reaches the next attempt.
        for lesson_id in practice_of:
            steps = content.lesson(lesson_id).steps
            sources += [(f"lesson:{lesson_id}", s) for s in steps if isinstance(s, PracticeStep)]
    return AssessmentPlan(
        bundle_id, assessment.feedback, assessment.pass_score, assessment.shuffle, sources
    )


def _lessons_of(content: Scope, topic_id: str) -> list[str]:
    """The lessons of a topic that learners see, in order."""
    if not isinstance(content, CourseContent):
        return []
    topics = content.structure().topics
    return next((list(topic.lessons) for topic in topics if topic.id == topic_id), [])


@dataclass(frozen=True, slots=True)
class Snapshot:
    """What an attempt stores about its exercises. Nothing in it changes afterwards."""

    items: list[dict[str, Any]]
    texts: dict[str, dict[str, str]]


def build_snapshot(content: Scope, plan: AssessmentPlan, rng: Random) -> Snapshot:
    """Expand generators and freeze the exercises, with their texts in every language."""
    specs: list[ExerciseSpecModel] = []
    # Where each key of the snapshot comes from: (bundle, key there).
    origins: dict[str, tuple[str, str]] = {}
    for bundle_id, source in plan.sources:
        made: list[ExerciseSpecModel] = []
        if source.exercise is not None:
            made.append(source.exercise)
        elif source.generator is not None:
            made.extend(registry.generate(source.generator, rng))
        if bundle_id != plan.bundle_id:
            # Another lesson's keys may be named like this one's: they get its name before them.
            prefix = f"from.{bundle_id.rpartition('/')[2]}."
            for key in iter_l10n_keys(made):
                origins[prefix + key] = (bundle_id, key)
            made = [map_l10n_keys(spec, prefix.__add__) for spec in made]
        else:
            for key in iter_l10n_keys(made):
                origins[key] = (bundle_id, key)
        specs.extend(made)
    if plan.shuffle:
        rng.shuffle(specs)

    texts: dict[str, dict[str, str]] = {}
    for key, (bundle_id, original) in origins.items():
        for locale, translations in content.messages(bundle_id).items():
            if original in translations:
                texts.setdefault(locale, {})[key] = translations[original]
    return Snapshot(items=[registry.dump_spec(spec) for spec in specs], texts=texts)
