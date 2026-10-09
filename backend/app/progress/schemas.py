from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.core.schema import CamelModel

Status = Literal["not_started", "in_progress", "completed"]


class LessonProgressOut(CamelModel):
    status: Status
    unlocked: bool
    last_step: int
    best_score: float | None


class TopicProgressOut(CamelModel):
    status: Status
    unlocked: bool
    check_unlocked: bool
    best_score: float | None


class ProgressOut(CamelModel):
    """Progress for every lesson and topic of the course, keyed by id."""

    lessons: dict[str, LessonProgressOut]
    topics: dict[str, TopicProgressOut]


class PositionIn(CamelModel):
    step_index: int = Field(ge=0, le=500)
