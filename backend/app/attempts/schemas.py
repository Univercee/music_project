from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from app.attempts.models import TARGET_LENGTH
from app.core.schema import CamelModel
from app.exercises.schema import Answer, PublicExercise

AttemptKind = Literal["practice", "lesson_test", "topic_check"]
AttemptStatus = Literal["in_progress", "finished", "abandoned"]
FeedbackMode = Literal["immediate", "on_finish"]


class AttemptStart(CamelModel):
    kind: AttemptKind
    target_id: str = Field(
        max_length=TARGET_LENGTH,
        pattern=r"^[a-z0-9-]+(/[a-z0-9-]+){2,3}$",
        description="The address of a lesson (`author/course/lesson`, with `-` for no "
        "course) or of a topic (`author/course/topic`); for practice, of a lesson "
        "followed by the step: `author/course/lesson/step`",
    )
    restart: bool = Field(
        default=False, description="Abandon the open attempt, if any, and begin a fresh one"
    )


class ItemResult(CamelModel):
    """What the learner answered and, once `revealed`, how it was graded."""

    answer: Answer
    tries: int
    revealed: bool
    score: float | None = None
    correct: bool | None = None
    solution: Answer | None = None
    details: dict[str, Any] | None = None


class AttemptItemOut(CamelModel):
    index: int
    exercise: PublicExercise
    result: ItemResult | None


class AttemptOut(CamelModel):
    id: uuid.UUID
    kind: AttemptKind
    target_id: str
    status: AttemptStatus
    feedback: FeedbackMode
    pass_score: float
    items: list[AttemptItemOut]
    score: float | None
    passed: bool | None
    started_at: datetime
    finished_at: datetime | None


class AnswerIn(CamelModel):
    item_index: int = Field(ge=0)
    answer: Answer


class AnswerOut(CamelModel):
    item_index: int
    result: ItemResult


class AttemptSummaryOut(CamelModel):
    """One finished run of a lesson test or a topic check, as a line of the history."""

    id: uuid.UUID
    kind: Literal["lesson_test", "topic_check"]
    target_id: str
    title: str = Field(description="The lesson or topic it was a test of, as it is called now")
    root_kind: Literal["course", "lesson"] | None = Field(
        description="What the target belongs to: a course, or a lesson that stands alone"
    )
    root_id: str | None
    score: float
    passed: bool
    pass_score: float
    item_count: int
    started_at: datetime
    finished_at: datetime


class HistoryPageOut(CamelModel):
    items: list[AttemptSummaryOut]
    next_cursor: str | None = None
