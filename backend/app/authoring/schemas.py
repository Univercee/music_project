"""Wire shapes of the content editor API.

Drafts travel as free-form JSON here, because they are produced by walking stored
documents rather than by a model. Their precise shape is still published: fields
tagged `x-draft` are replaced in the OpenAPI document by a schema derived from the
content models (see openapi.py), so the client gets real types for them.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import Field

from app.content.validation import Problem
from app.core.errors import AppError
from app.core.schema import CamelModel
from app.exercises.schema import Answer, PublicExercise

Visibility = Literal["private", "public"]
ModerationState = Literal["ok", "under_review", "blocked"]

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
    id: str = Field(description="As the course's documents name it: the last part of its address")
    title: Texts
    retired: bool


class TopicNode(CamelModel):
    id: str = Field(description="As the course's documents name it: the last part of its address")
    title: Texts
    retired: bool
    lessons: list[LessonNode]


class PublicationOut(CamelModel):
    """Who can see a course or a standalone lesson, as its author set it."""

    visibility: Visibility = Field(
        description="private: the author and those given access; public: listed in the hub"
    )
    archived: bool = Field(description="Withdrawn by the author: nobody else sees it")
    moderation_state: ModerationState = Field(
        description="blocked: a moderator closed it to everyone but the author"
    )
    moderation_note: str | None = Field(
        default=None, description="What the moderator wrote when blocking it"
    )


class ContentTreeOut(CamelModel):
    """The whole course at a glance, hidden topics and lessons included."""

    id: str = Field(description="The address of the course: `author/course`")
    publication: PublicationOut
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


class StandaloneLessonOut(CamelModel):
    """A lesson that stands alone, as its author edits it."""

    id: str = Field(description="Its address: `author/-/lesson`")
    revision: str
    locales: list[str]
    default_locale: str
    publication: PublicationOut
    lesson: LessonDraft


class SaveStandaloneLessonIn(CamelModel):
    base_revision: str = Field(description="The revision this edit started from")
    lesson: LessonDraft


class NewStandaloneLessonIn(CamelModel):
    """A lesson outside any course. Its address is made from its title."""

    locales: list[str] = Field(min_length=1, max_length=10, description="Fixed afterwards")
    default_locale: str
    lesson: LessonDraft


class NewCourseIn(CamelModel):
    """A course. Its address is made from its title in the default language."""

    locales: list[str] = Field(min_length=1, max_length=10)
    default_locale: str
    title: dict[str, str] = Field(description="The title per language; required in the default one")


class CreatedOut(CamelModel):
    id: str = Field(description="The address of what was created")


class PublicationIn(CamelModel):
    """Only what is given changes."""

    visibility: Visibility | None = None
    archived: bool | None = None


class StudioItemOut(CamelModel):
    """One of the author's own courses or standalone lessons."""

    kind: Literal["course", "lesson"]
    id: str
    title: Texts
    locales: list[str]
    default_locale: str | None
    publication: PublicationOut
    topic_count: int | None = None
    lesson_count: int | None = None
    updated_at: datetime


class StudioOut(CamelModel):
    """Everything the asking teacher has authored."""

    courses: list[StudioItemOut]
    lessons: list[StudioItemOut]
    languages: list[str] = Field(description="Languages content can be written in")
    max_courses: int
    max_lessons: int


class SaveCourseIn(CamelModel):
    base_revision: str = Field(description="The revision this edit started from")
    course: CourseDraft


class SaveTopicIn(CamelModel):
    base_revision: str = Field(description="The revision this edit started from")
    topic: TopicDraft


class NewTopicIn(CamelModel):
    """A topic, added at the end of the course. Its address is made from its title."""

    topic: TopicDraft


class SaveLessonIn(CamelModel):
    base_revision: str = Field(description="The revision this edit started from")
    lesson: LessonDraft


class NewLessonIn(CamelModel):
    """A lesson, added at the end of a topic. Its address is made from its title."""

    topic_id: str = Field(description="The topic it goes into, as the tree names it")
    lesson: LessonDraft


class SaveOut(CamelModel):
    id: str = Field(
        description="The address of what was saved. For something new, the address it was "
        "given (or, in a dry run, would be given)"
    )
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


class ExerciseTypeOut(CamelModel):
    """What a form for one exercise type is built from."""

    exercise: Json = Field(description="JSON Schema of an authored exercise of this type")
    generator: Json | None = Field(
        description="JSON Schema of its generator item, when the type can generate"
    )


class ExerciseTypesOut(CamelModel):
    types: dict[str, ExerciseTypeOut]
    widgets: list[str] = Field(description="Every x-widget name the schemas use")


class PreviewIn(CamelModel):
    """One item of a draft, as the editor holds it: `exercise` or `generator`."""

    item: Json
    locale: str = Field(min_length=2, max_length=16)
    default_locale: str | None = Field(default=None, min_length=2, max_length=16)
    seed: int = Field(default=0, ge=0, le=1_000_000, description="Varies what a generator deals")


class PreviewItemOut(CamelModel):
    exercise: PublicExercise
    solution: Answer


class PreviewOut(CamelModel):
    items: list[PreviewItemOut]


class ContentInvalid(AppError):
    """The draft cannot be saved. `details.problems` says why, fault by fault."""

    status_code = 422
    code = "content_invalid"

    def __init__(self, problems: list[Problem]) -> None:
        super().__init__(
            "the content has problems",
            details={"problems": [ProblemOut.of(p).model_dump() for p in problems]},
        )
