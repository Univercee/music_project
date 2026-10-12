"""Turns a piece of content (practice step, lesson test, topic check) into attempt items."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from random import Random
from typing import Any

from app.content.models import ItemSource, PracticeStep
from app.content.service import Scope
from app.content.validation import iter_l10n_keys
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
    sources: Sequence[ItemSource]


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
        return AssessmentPlan(bundle_id, "immediate", 1.0, False, [step])
    assessment = (
        content.topic(target_id).check if kind == "topic_check" else content.lesson(target_id).test
    )
    return AssessmentPlan(
        bundle_id, assessment.feedback, assessment.pass_score, assessment.shuffle, assessment.items
    )


@dataclass(frozen=True, slots=True)
class Snapshot:
    """What an attempt stores about its exercises. Nothing in it changes afterwards."""

    items: list[dict[str, Any]]
    texts: dict[str, dict[str, str]]


def build_snapshot(content: Scope, plan: AssessmentPlan, rng: Random) -> Snapshot:
    """Expand generators and freeze the exercises, with their texts in every language."""
    specs: list[ExerciseSpecModel] = []
    for source in plan.sources:
        if source.exercise is not None:
            specs.append(source.exercise)
        elif source.generator is not None:
            specs.extend(registry.generate(source.generator, rng))
    if plan.shuffle:
        rng.shuffle(specs)

    keys = set(iter_l10n_keys(specs))
    messages = content.messages(plan.bundle_id)
    texts = {
        locale: {key: translations[key] for key in keys if key in translations}
        for locale, translations in messages.items()
    }
    return Snapshot(items=[registry.dump_spec(spec) for spec in specs], texts=texts)
