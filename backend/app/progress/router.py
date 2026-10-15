from __future__ import annotations

from fastapi import APIRouter, status

from app.auth.deps import MaybeUser, SubjectDep, subject_of
from app.content.address import (
    AuthorPart,
    CourseOrNone,
    SlugPart,
    course_address,
    lesson_address,
)
from app.progress.schemas import LessonProgressOut, PositionIn, ProgressOut
from app.progress.service import ProgressServiceDep

router = APIRouter(prefix="/progress", tags=["progress"])


@router.get("/{author}/{course}", response_model=ProgressOut)
async def get_course_progress(
    author: AuthorPart, course: SlugPart, user: MaybeUser, service: ProgressServiceDep
) -> ProgressOut:
    """Status and unlock state of every lesson and topic of a course, for the learner.

    Without an account nothing is done yet: what is open is what a learner starting
    the course may open (in a course that opens in order, its first lesson)."""
    return await service.course_progress(subject_of(user), course_address(author, course))


@router.get("/{author}/{course}/{lesson}", response_model=LessonProgressOut)
async def get_lesson_progress(
    author: AuthorPart,
    course: CourseOrNone,
    lesson: SlugPart,
    user: MaybeUser,
    service: ProgressServiceDep,
) -> LessonProgressOut:
    """Progress in one lesson, whether it is part of a course or stands alone (`-`)."""
    return await service.lesson_progress(subject_of(user), lesson_address(author, course, lesson))


@router.put("/{author}/{course}/{lesson}/position", status_code=status.HTTP_204_NO_CONTENT)
async def set_position(
    author: AuthorPart,
    course: CourseOrNone,
    lesson: SlugPart,
    data: PositionIn,
    subject: SubjectDep,
    service: ProgressServiceDep,
) -> None:
    """Remember how far the learner got in a lesson. Safe to repeat and to reorder."""
    await service.set_position(subject, lesson_address(author, course, lesson), data.step_index)
