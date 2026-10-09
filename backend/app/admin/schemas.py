"""Wire shapes of the content editor API.

Drafts travel as free-form JSON here, because they are produced by walking stored
documents rather than by a model. Their precise shape is still published: fields
tagged `x-draft` are replaced in the OpenAPI document by a schema derived from the
content models (see openapi.py), so the client gets real types for them.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import Field

from app.content.validation import Problem
from app.core.errors import AppError
from app.core.schema import CamelModel

Json = dict[str, Any]


def _draft(model_name: str) -> Any:
    """A JSON field whose published schema is the draft form of a content model."""
    return Field(json_schema_extra={"x-draft": model_name})


CourseDraft = Annotated[Json, _draft("Course")]
TopicDraft = Annotated[Json, _draft("Topic")]
LessonDraft = Annotated[Json, _draft("Lesson")]

# Language -> text.
Texts = dict[str, str]


class LessonNode(CamelModel):
    id: str
    title: Texts
    retired: bool


class TopicNode(CamelModel):
    id: str
    title: Texts
    retired: bool
    lessons: list[LessonNode]


class ContentTreeOut(CamelModel):
    """The whole course at a glance, hidden topics and lessons included."""

    content_version: str
    locales: list[str]
    default_locale: str
    topics: list[TopicNode]


class ProblemOut(CamelModel):
    severity: Literal["error", "warning"]
    where: str
    message: str

    @classmethod
    def of(cls, problem: Problem) -> ProblemOut:
        return cls(severity=problem.severity, where=problem.where, message=problem.message)


class CourseDraftOut(CamelModel):
    revision: str
    course: CourseDraft


class TopicDraftOut(CamelModel):
    revision: str
    topic: TopicDraft


class LessonDraftOut(CamelModel):
    revision: str
    topic_id: str
    lesson: LessonDraft


class SaveCourseIn(CamelModel):
    base_revision: str = Field(description="The revision this edit started from")
    course: CourseDraft


class SaveTopicIn(CamelModel):
    base_revision: str | None = Field(
        default=None, description="The revision this edit started from; null creates the topic"
    )
    topic: TopicDraft


class SaveLessonIn(CamelModel):
    base_revision: str | None = Field(
        default=None, description="The revision this edit started from; null creates the lesson"
    )
    topic_id: str | None = Field(default=None, description="Where a new lesson goes")
    lesson: LessonDraft


class SaveOut(CamelModel):
    saved: bool = Field(description="False for a dry run: the draft was only checked")
    revision: str
    content_version: str
    problems: list[ProblemOut] = Field(description="Warnings; errors are reported as 422")


class TemplatesOut(CamelModel):
    """Valid starting points for everything an author can add."""

    lesson: LessonDraft
    topic: TopicDraft
    theory_step: Annotated[Json, _draft("TheoryStep")]
    practice_step: Annotated[Json, _draft("PracticeStep")]
    item: Annotated[Json, _draft("ItemSource")]
    blocks: dict[str, Json]
    exercises: dict[str, Json]
    generators: dict[str, Json]


class ContentInvalid(AppError):
    """The draft cannot be saved. `details.problems` says why, fault by fault."""

    status_code = 422
    code = "content_invalid"

    def __init__(self, problems: list[Problem]) -> None:
        super().__init__(
            "the content has problems",
            details={"problems": [ProblemOut.of(p).model_dump() for p in problems]},
        )
