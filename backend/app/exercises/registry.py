"""Dispatch by exercise type. The rest of the application only talks to these functions."""

from __future__ import annotations

from random import Random
from typing import Any

from pydantic import TypeAdapter

from app.exercises.base import ExerciseType, Grade, Translate
from app.exercises.schema import Answer, AnswerModel, PublicExercise
from app.exercises.types import (
    ALL_TYPES,
    ExerciseSpec,
    ExerciseSpecModel,
    GeneratorSpecModel,
)

EXERCISE_TYPES: dict[str, ExerciseType[Any, Any]] = {plugin.name: plugin for plugin in ALL_TYPES}

_spec_adapter: TypeAdapter[ExerciseSpecModel] = TypeAdapter(ExerciseSpec)
_answer_adapter: TypeAdapter[AnswerModel] = TypeAdapter(Answer)


def parse_spec(data: Any) -> ExerciseSpecModel:
    return _spec_adapter.validate_python(data)


def dump_spec(spec: ExerciseSpecModel) -> dict[str, Any]:
    return spec.model_dump(mode="json", by_alias=True)


def parse_answer(data: Any) -> AnswerModel:
    return _answer_adapter.validate_python(data)


def to_public(spec: ExerciseSpecModel, t: Translate) -> PublicExercise:
    return EXERCISE_TYPES[spec.type].public(spec, t)


def solution(spec: ExerciseSpecModel) -> AnswerModel:
    return EXERCISE_TYPES[spec.type].solution(spec)


def grade(spec: ExerciseSpecModel, answer: AnswerModel) -> Grade:
    return EXERCISE_TYPES[spec.type].grade(spec, answer)


def generate(generator: GeneratorSpecModel, rng: Random) -> list[ExerciseSpecModel]:
    plugin = EXERCISE_TYPES[generator.type]
    return plugin.generate_many(generator.params, generator.count, rng)
