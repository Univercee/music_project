"""The studio API: a teacher writing and publishing their own courses and lessons.

Every endpoint needs the teacher role, and everything that names a course or a
lesson needs its author: nobody else edits it, whatever other roles they hold.
What an account may not edit and may not even see answers 404, like an address
that names nothing.

A course is `/authoring/{author}/{course}`; a lesson that stands alone has `-`
where the course would be. Nothing here takes an identifier from the author: a
new course, topic or lesson is created with POST and named after its title.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.auth.deps import CurrentUser, SettingsDep, SubjectDep, require_role
from app.authoring.checks import checked
from app.authoring.preview import preview_item
from app.authoring.schemas import (
    ContentTreeOut,
    CourseDraftOut,
    CreatedOut,
    ExerciseTypesOut,
    LessonDraftOut,
    NewCourseIn,
    NewLessonIn,
    NewStandaloneLessonIn,
    NewTopicIn,
    PreviewIn,
    PreviewOut,
    PublicationIn,
    PublicationOut,
    SaveCourseIn,
    SaveLessonIn,
    SaveOut,
    SaveStandaloneLessonIn,
    SaveTopicIn,
    StandaloneLessonOut,
    StudioOut,
    TemplatesOut,
    TopicDraftOut,
)
from app.authoring.service import ContentEditor
from app.authoring.studio import Studio
from app.authoring.templates import templates
from app.content.access import require_edit
from app.content.address import (
    NO_COURSE,
    AuthorPart,
    SlugPart,
    course_address,
    standalone_address,
)
from app.content.catalog_store import COURSE
from app.content.reader import ReaderDep
from app.core.authz import ROLE_TEACHER
from app.core.db import SessionDep
from app.core.errors import NotFoundError
from app.exercises.editor_schema import editor_schemas, widgets_used

router = APIRouter(
    prefix="/authoring", tags=["authoring"], dependencies=[Depends(require_role(ROLE_TEACHER))]
)

DryRun = Annotated[
    bool, Query(alias="dryRun", description="Check the draft and report problems; save nothing")
]
# A lesson that stands alone, in a path: "-" where its course would be.
ALONE = f"/{{author}}/{NO_COURSE}/lessons/{{lesson}}"


def get_studio(session: SessionDep, reader: ReaderDep, settings: SettingsDep) -> Studio:
    return Studio(session, reader, settings)


StudioDep = Annotated[Studio, Depends(get_studio)]


async def own_course(
    author: AuthorPart, course: SlugPart, reader: ReaderDep, subject: SubjectDep
) -> str:
    """The address of an existing course, for its author."""
    course_id = course_address(author, course)
    require_edit(subject, await reader.course_root(course_id))
    return course_id


OwnCourse = Annotated[str, Depends(own_course)]


def get_editor(
    course_id: OwnCourse, session: SessionDep, reader: ReaderDep, studio: StudioDep
) -> ContentEditor:
    """The editor of a course, for its author."""
    return ContentEditor(session, reader, course_id, studio.require_room_for_lesson)


EditorDep = Annotated[ContentEditor, Depends(get_editor)]


async def own_standalone_lesson(
    author: AuthorPart, lesson: SlugPart, reader: ReaderDep, subject: SubjectDep
) -> str:
    """The address of an existing standalone lesson, for its author. A lesson of a
    course is edited through its course and is not found here."""
    lesson_id = standalone_address(author, lesson)
    root = await reader.lesson_root(lesson_id)
    if root.kind == COURSE:
        raise NotFoundError("not found", code="lesson_not_found")
    require_edit(subject, root)
    return lesson_id


OwnLesson = Annotated[str, Depends(own_standalone_lesson)]


# ------------------------------------------------------------------------- the studio


@router.get("", response_model=StudioOut)
async def get_studio_items(user: CurrentUser, studio: StudioDep) -> StudioOut:
    """Everything the teacher has authored: courses and standalone lessons."""
    return await studio.items(user.id)


@router.get("/templates", response_model=TemplatesOut)
async def get_templates(
    reader: ReaderDep,
    locales: Annotated[
        list[str] | None, Query(description="Languages the texts are written in")
    ] = None,
) -> TemplatesOut:
    """Valid starting points for a new lesson, topic, step, block or exercise."""
    known = (await reader.glossaries()).locales
    chosen = [locale for locale in locales or known if locale in known] or list(known)
    return TemplatesOut.model_validate(templates(chosen))


@router.get("/exercise-types", response_model=ExerciseTypesOut)
async def get_exercise_types() -> ExerciseTypesOut:
    """The schema of every exercise type and of its generator: what the editor
    builds its forms from. A type added on the server appears here by itself."""
    schemas = editor_schemas()
    return ExerciseTypesOut.model_validate(
        {"types": schemas, "widgets": sorted(widgets_used(schemas))}
    )


@router.post("/preview", response_model=PreviewOut)
async def preview_exercise(data: PreviewIn) -> PreviewOut:
    """An item of a draft as a learner would be shown it. Nothing is saved.

    A generator answers with a few samples; `seed` varies them.
    """
    return await checked(preview_item, data.item, data.locale, data.default_locale, data.seed)


@router.post("/courses", response_model=CreatedOut, status_code=status.HTTP_201_CREATED)
async def create_course(data: NewCourseIn, user: CurrentUser, studio: StudioDep) -> CreatedOut:
    """Start a course. It is private and empty until its author says otherwise, and
    its address is made from its title."""
    return await studio.create_course(user.id, data)


@router.post("/lessons", response_model=SaveOut)
async def create_standalone_lesson(
    payload: NewStandaloneLessonIn, user: CurrentUser, studio: StudioDep, dry_run: DryRun = False
) -> SaveOut:
    """Start a lesson outside any course: private, in the languages given, at an
    address made from its title."""
    return await studio.create_lesson(payload, user.id, dry_run=dry_run)


# ------------------------------------------------------------- lessons that stand alone
# Before the routes of a course: "-" must not be taken for the name of one.


@router.get(ALONE, response_model=StandaloneLessonOut)
async def get_standalone_lesson(lesson_id: OwnLesson, studio: StudioDep) -> StandaloneLessonOut:
    return await studio.lesson_draft(lesson_id)


@router.put(ALONE, response_model=SaveOut)
async def save_standalone_lesson(
    lesson_id: OwnLesson,
    payload: SaveStandaloneLessonIn,
    subject: SubjectDep,
    studio: StudioDep,
    dry_run: DryRun = False,
) -> SaveOut:
    """Save a standalone lesson."""
    return await studio.save_lesson(lesson_id, payload, subject.id, dry_run=dry_run)


@router.put(f"{ALONE}/publication", response_model=PublicationOut)
async def publish_standalone_lesson(
    lesson_id: OwnLesson, data: PublicationIn, studio: StudioDep
) -> PublicationOut:
    """Make the lesson public or private, or withdraw it (archive) and bring it back."""
    return await studio.publish_lesson(lesson_id, data)


# ----------------------------------------------------------------------------- courses


@router.get("/{author}/{course}", response_model=ContentTreeOut)
async def get_course_tree(editor: EditorDep) -> ContentTreeOut:
    """Every topic and lesson of the course, including those hidden from learners."""
    return await editor.tree()


@router.put("/{author}/{course}/publication", response_model=PublicationOut)
async def publish_course(
    course_id: OwnCourse, data: PublicationIn, studio: StudioDep
) -> PublicationOut:
    """Make the course public or private, or withdraw it (archive) and bring it back."""
    return await studio.publish_course(course_id, data)


@router.get("/{author}/{course}/course", response_model=CourseDraftOut)
async def get_course_draft(editor: EditorDep) -> CourseDraftOut:
    return await editor.course_draft()


@router.put("/{author}/{course}/course", response_model=SaveOut)
async def save_course(
    payload: SaveCourseIn, editor: EditorDep, user: CurrentUser, dry_run: DryRun = False
) -> SaveOut:
    """Change the course title, how lessons unlock and the order of topics."""
    return await editor.save_course(payload, user.id, dry_run=dry_run)


@router.post("/{author}/{course}/topics", response_model=SaveOut)
async def create_topic(
    payload: NewTopicIn, editor: EditorDep, user: CurrentUser, dry_run: DryRun = False
) -> SaveOut:
    """Add a topic at the end of the course. It is named after its title."""
    return await editor.create_topic(payload, user.id, dry_run=dry_run)


@router.get("/{author}/{course}/topics/{topic}", response_model=TopicDraftOut)
async def get_topic_draft(topic: SlugPart, editor: EditorDep) -> TopicDraftOut:
    return await editor.topic_draft(topic)


@router.put("/{author}/{course}/topics/{topic}", response_model=SaveOut)
async def save_topic(
    topic: SlugPart,
    payload: SaveTopicIn,
    editor: EditorDep,
    user: CurrentUser,
    dry_run: DryRun = False,
) -> SaveOut:
    """Save a topic."""
    return await editor.save_topic(topic, payload, user.id, dry_run=dry_run)


@router.post("/{author}/{course}/lessons", response_model=SaveOut)
async def create_lesson(
    payload: NewLessonIn, editor: EditorDep, user: CurrentUser, dry_run: DryRun = False
) -> SaveOut:
    """Add a lesson at the end of the topic `topicId`. It is named after its title."""
    return await editor.create_lesson(payload, user.id, dry_run=dry_run)


@router.get("/{author}/{course}/lessons/{lesson}", response_model=LessonDraftOut)
async def get_lesson_draft(lesson: SlugPart, editor: EditorDep) -> LessonDraftOut:
    return await editor.lesson_draft(lesson)


@router.put("/{author}/{course}/lessons/{lesson}", response_model=SaveOut)
async def save_lesson(
    lesson: SlugPart,
    payload: SaveLessonIn,
    editor: EditorDep,
    user: CurrentUser,
    dry_run: DryRun = False,
) -> SaveOut:
    """Save a lesson of the course."""
    return await editor.save_lesson(lesson, payload, user.id, dry_run=dry_run)
