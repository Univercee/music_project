"""Content as served to the client: localized, and without any exercise details.

Practice steps and assessments only expose how many items they hold. The exercises
themselves are handed out by the attempts API, one snapshot per attempt.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field

from app.core.schema import CamelModel
from app.exercises.schema import AudioSpec
from app.music.notation import PitchStr, Score


class MarkdownBlockOut(CamelModel):
    type: Literal["markdown"] = "markdown"
    text: str


class CalloutBlockOut(CamelModel):
    type: Literal["callout"] = "callout"
    variant: Literal["info", "tip", "warning"]
    text: str


class NotationBlockOut(CamelModel):
    type: Literal["notation"] = "notation"
    score: Score
    audio: AudioSpec | None = Field(description="Present when the example can be played")
    caption: str | None


class AudioBlockOut(CamelModel):
    type: Literal["audio"] = "audio"
    audio: AudioSpec
    caption: str | None


class KeyboardBlockOut(CamelModel):
    type: Literal["keyboard"] = "keyboard"
    low: PitchStr
    high: PitchStr
    highlight: list[PitchStr]
    labels: bool
    caption: str | None


BlockOut = Annotated[
    MarkdownBlockOut | CalloutBlockOut | NotationBlockOut | AudioBlockOut | KeyboardBlockOut,
    Field(discriminator="type"),
]


class TheoryStepOut(CamelModel):
    id: str
    kind: Literal["theory"] = "theory"
    title: str | None
    blocks: list[BlockOut]


class PracticeStepOut(CamelModel):
    id: str
    kind: Literal["practice"] = "practice"
    title: str | None
    item_count: int


StepOut = Annotated[TheoryStepOut | PracticeStepOut, Field(discriminator="kind")]


class AssessmentInfo(CamelModel):
    item_count: int
    pass_score: float


class LessonOut(CamelModel):
    id: str = Field(description="Its address: `author/course/lesson`, or `author/-/lesson`")
    course_id: str | None = Field(description="The course it belongs to; null if it stands alone")
    topic_id: str | None = Field(description="Its topic in that course")
    can_edit: bool = Field(default=False, description="Whether the asking account is its author")
    title: str
    description: str | None
    estimated_minutes: int
    steps: list[StepOut]
    test: AssessmentInfo


class LessonSummary(CamelModel):
    id: str
    title: str
    description: str | None
    estimated_minutes: int
    step_count: int


class TopicOut(CamelModel):
    id: str
    title: str
    description: str | None
    lessons: list[LessonSummary]
    check: AssessmentInfo


class AuthorOut(CamelModel):
    id: uuid.UUID
    name: str
    handle: str = Field(description="What the addresses of everything they publish start with")
    official: bool = Field(description="The account that publishes the official course")


class CourseOut(CamelModel):
    id: str = Field(description="Its address: `author/course`")
    title: str
    author: AuthorOut | None = None
    visibility: Literal["private", "public"] = "public"
    can_edit: bool = Field(default=False, description="Whether the asking account is its author")
    content_version: str
    locale: str
    locales: list[str]
    unlock: Literal["sequential", "free"]
    topics: list[TopicOut]


class CatalogItemOut(CamelModel):
    """A card of the hub: a whole course, or a lesson that stands alone."""

    kind: Literal["course", "lesson"]
    id: str = Field(description="Its address, which is also the path of its page")
    title: str
    description: str | None
    author: AuthorOut
    locales: list[str]
    # Courses: how much there is in it. Lessons: how long one takes.
    topic_count: int | None = None
    lesson_count: int | None = None
    estimated_minutes: int | None = None
    updated_at: datetime


class CatalogPageOut(CamelModel):
    items: list[CatalogItemOut]
    next_cursor: str | None = None
