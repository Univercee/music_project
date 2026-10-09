"""Content as served to the client: localized, and without any exercise details.

Practice steps and assessments only expose how many items they hold. The exercises
themselves are handed out by the attempts API, one snapshot per attempt.
"""

from __future__ import annotations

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
    id: str
    topic_id: str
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


class CourseOut(CamelModel):
    id: str
    title: str
    content_version: str
    locale: str
    locales: list[str]
    unlock: Literal["sequential", "free"]
    topics: list[TopicOut]
