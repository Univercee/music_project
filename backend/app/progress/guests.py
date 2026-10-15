"""What a guest's progress becomes when it signs in (see auth/guests.py).

It is merged into the account's the way every progress write is (progress/service.py):
forward only. Of two rows for the same lesson or topic the result is the further one:
completed if either is, the best score and the furthest step of the two, the earlier
completion date.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import case, func, literal, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import utcnow
from app.progress.models import COMPLETED, LessonProgress, TopicProgress


async def adopt_progress(session: AsyncSession, guest_id: uuid.UUID, user_id: uuid.UUID) -> None:
    """Registered with `auth.hooks.on_guest_merged`. Does not commit; the guest's own
    rows go when the guest does."""
    lessons = insert(LessonProgress).from_select(
        ["user_id", "lesson_id", "status", "last_step", "best_score", "completed_at", "updated_at"],
        select(
            literal(user_id, LessonProgress.user_id.type),
            LessonProgress.lesson_id,
            LessonProgress.status,
            LessonProgress.last_step,
            LessonProgress.best_score,
            LessonProgress.completed_at,
            LessonProgress.updated_at,
        ).where(LessonProgress.user_id == guest_id),
    )
    await session.execute(
        lessons.on_conflict_do_update(
            index_elements=[LessonProgress.user_id, LessonProgress.lesson_id],
            set_=_further(LessonProgress, lessons.excluded)
            | {"last_step": func.greatest(LessonProgress.last_step, lessons.excluded.last_step)},
        )
    )
    topics = insert(TopicProgress).from_select(
        ["user_id", "topic_id", "status", "best_score", "completed_at", "updated_at"],
        select(
            literal(user_id, TopicProgress.user_id.type),
            TopicProgress.topic_id,
            TopicProgress.status,
            TopicProgress.best_score,
            TopicProgress.completed_at,
            TopicProgress.updated_at,
        ).where(TopicProgress.user_id == guest_id),
    )
    await session.execute(
        topics.on_conflict_do_update(
            index_elements=[TopicProgress.user_id, TopicProgress.topic_id],
            set_=_further(TopicProgress, topics.excluded),
        )
    )


def _further(model: type[LessonProgress] | type[TopicProgress], excluded: Any) -> dict[str, Any]:
    # GREATEST and LEAST skip a null: a score or a date only one of the rows has is kept.
    return {
        "status": case((model.status == COMPLETED, COMPLETED), else_=excluded.status),
        "best_score": func.greatest(model.best_score, excluded.best_score),
        "completed_at": func.least(model.completed_at, excluded.completed_at),
        "updated_at": utcnow(),
    }
