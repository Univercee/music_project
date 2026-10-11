from __future__ import annotations

from fastapi import APIRouter, status

from app.auth.deps import SubjectDep
from app.progress.schemas import LessonProgressOut, PositionIn, ProgressOut
from app.progress.service import ProgressServiceDep

router = APIRouter(prefix="/progress", tags=["progress"])


@router.get("/courses/{course_id}", response_model=ProgressOut)
async def get_course_progress(
    course_id: str, subject: SubjectDep, service: ProgressServiceDep
) -> ProgressOut:
    """Status and unlock state of every lesson and topic of a course, for the signed-in learner."""
    return await service.course_progress(subject, course_id)


@router.get("/lessons/{lesson_id}", response_model=LessonProgressOut)
async def get_lesson_progress(
    lesson_id: str, subject: SubjectDep, service: ProgressServiceDep
) -> LessonProgressOut:
    """Progress in one lesson, whether it is part of a course or stands alone."""
    return await service.lesson_progress(subject, lesson_id)


@router.put("/lessons/{lesson_id}/position", status_code=status.HTTP_204_NO_CONTENT)
async def set_position(
    lesson_id: str, data: PositionIn, subject: SubjectDep, service: ProgressServiceDep
) -> None:
    """Remember how far the learner got in a lesson. Safe to repeat and to reorder."""
    await service.set_position(subject, lesson_id, data.step_index)
