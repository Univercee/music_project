"""The plugin contract every exercise type implements."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from random import Random
from typing import Any

from pydantic import BaseModel

from app.exercises.schema import AnswerModel, PublicExercise

# Resolves an i18n key to text in the reader's language; None stays None.
Translate = Callable[[str | None], str | None]

_MAX_DISTINCT_TRIES = 12


class WrongAnswerKind(Exception):
    """The answer has a shape this exercise does not accept."""


@dataclass(frozen=True, slots=True)
class Grade:
    score: float
    correct: bool
    details: dict[str, Any] = field(default_factory=dict)


def expect[A: BaseModel](answer: AnswerModel, kind: type[A]) -> A:
    if not isinstance(answer, kind):
        raise WrongAnswerKind(f"expected {kind.__name__}, got {type(answer).__name__}")
    return answer


class ExerciseType[SpecT: BaseModel, ParamsT: BaseModel](ABC):
    """One exercise type: its authored shape, client projection, solution and grader.

    `spec_model` is the exercise as written in content JSON (and stored in attempt
    snapshots); `generator_model`, if set, describes a generator item producing specs.
    """

    name: str
    spec_model: type[SpecT]
    generator_model: type[BaseModel] | None = None

    @abstractmethod
    def public(self, spec: SpecT, t: Translate) -> PublicExercise:
        """What the client may see. Must not include the solution."""

    @abstractmethod
    def solution(self, spec: SpecT) -> AnswerModel:
        """The canonical correct answer, revealed in feedback and used to self-check content."""

    @abstractmethod
    def grade(self, spec: SpecT, answer: AnswerModel) -> Grade: ...

    def generate(self, params: ParamsT, rng: Random) -> SpecT:
        raise NotImplementedError(f"{self.name} has no generator")

    def generate_many(self, params: ParamsT, count: int, rng: Random) -> list[SpecT]:
        """Generate `count` specs, avoiding an immediate repeat where the pool allows it."""
        specs: list[SpecT] = []
        for _ in range(count):
            spec = self.generate(params, rng)
            for _ in range(_MAX_DISTINCT_TRIES):
                if not specs or spec != specs[-1]:
                    break
                spec = self.generate(params, rng)
            specs.append(spec)
        return specs
