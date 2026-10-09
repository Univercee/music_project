from __future__ import annotations

from fastapi import APIRouter, status

from app.auth.deps import CurrentUser, is_admin
from app.progress.schemas import PositionIn, ProgressOut
from app.progress.service import ProgressServiceDep

router = APIRouter(prefix="/progress", tags=["progress"])


@router.get("", response_model=ProgressOut)
async def get_progress(user: CurrentUser, service: ProgressServiceDep) -> ProgressOut:
    """Status and unlock state of every lesson and topic for the signed-in learner."""
    return await service.get_progress(user.id, unrestricted=is_admin(user))


@router.put("/lessons/{lesson_id}/position", status_code=status.HTTP_204_NO_CONTENT)
async def set_position(
    lesson_id: str, data: PositionIn, user: CurrentUser, service: ProgressServiceDep
) -> None:
    """Remember how far the learner got in a lesson. Safe to repeat and to reorder."""
    await service.set_position(user.id, lesson_id, data.step_index, unrestricted=is_admin(user))
