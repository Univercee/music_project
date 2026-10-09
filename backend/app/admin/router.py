"""Content editor API. Every endpoint requires the admin role."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request

from app.admin.schemas import (
    ContentTreeOut,
    CourseDraftOut,
    LessonDraftOut,
    SaveCourseIn,
    SaveLessonIn,
    SaveOut,
    SaveTopicIn,
    TemplatesOut,
    TopicDraftOut,
)
from app.admin.service import ContentEditor
from app.admin.templates import templates
from app.auth.deps import AdminUser, require_admin
from app.core.db import SessionDep
from app.core.schema import SLUG_PATTERN

router = APIRouter(prefix="/admin/content", tags=["admin"], dependencies=[Depends(require_admin)])


def get_editor(session: SessionDep, request: Request) -> ContentEditor:
    return ContentEditor(session, request.app.state.content)


EditorDep = Annotated[ContentEditor, Depends(get_editor)]
ContentId = Annotated[str, Path(pattern=SLUG_PATTERN, max_length=64)]
DryRun = Annotated[
    bool, Query(alias="dryRun", description="Check the draft and report problems; save nothing")
]


@router.get("", response_model=ContentTreeOut)
async def get_tree(editor: EditorDep) -> ContentTreeOut:
    """Every topic and lesson, including those hidden from learners."""
    return await editor.tree()


@router.get("/templates", response_model=TemplatesOut)
async def get_templates(editor: EditorDep) -> TemplatesOut:
    """Valid starting points for a new lesson, topic, step, block or exercise."""
    bundle = await editor.bundle()
    return TemplatesOut.model_validate(templates(bundle.course.locales))


@router.get("/course", response_model=CourseDraftOut)
async def get_course_draft(editor: EditorDep) -> CourseDraftOut:
    return await editor.course_draft()


@router.put("/course", response_model=SaveOut)
async def save_course(
    payload: SaveCourseIn, editor: EditorDep, user: AdminUser, dry_run: DryRun = False
) -> SaveOut:
    """Change the course title, how lessons unlock and the order of topics."""
    return await editor.save_course(payload, user.id, dry_run=dry_run)


@router.get("/topics/{topic_id}", response_model=TopicDraftOut)
async def get_topic_draft(topic_id: ContentId, editor: EditorDep) -> TopicDraftOut:
    return await editor.topic_draft(topic_id)


@router.put("/topics/{topic_id}", response_model=SaveOut)
async def save_topic(
    topic_id: ContentId,
    payload: SaveTopicIn,
    editor: EditorDep,
    user: AdminUser,
    dry_run: DryRun = False,
) -> SaveOut:
    """Save a topic. An id that does not exist yet creates the topic."""
    return await editor.save_topic(topic_id, payload, user.id, dry_run=dry_run)


@router.get("/lessons/{lesson_id}", response_model=LessonDraftOut)
async def get_lesson_draft(lesson_id: ContentId, editor: EditorDep) -> LessonDraftOut:
    return await editor.lesson_draft(lesson_id)


@router.put("/lessons/{lesson_id}", response_model=SaveOut)
async def save_lesson(
    lesson_id: ContentId,
    payload: SaveLessonIn,
    editor: EditorDep,
    user: AdminUser,
    dry_run: DryRun = False,
) -> SaveOut:
    """Save a lesson. An id that does not exist yet creates it in `topicId`."""
    return await editor.save_lesson(lesson_id, payload, user.id, dry_run=dry_run)
