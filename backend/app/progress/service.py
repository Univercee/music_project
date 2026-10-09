"""Progress use cases.

Every write is a single atomic upsert that only ever moves forward: a status is
never downgraded, a best score is a maximum, a position is the furthest step.
Merges are therefore commutative, so updates arriving late, twice or out of order
(several devices, retries, any replica) all converge to the same state.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import Depends
from sqlalchemy import case, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.content.service import ContentDep, ContentService, CourseStructure
from app.core.db import SessionDep, utcnow
from app.core.errors import ForbiddenError
from app.progress.models import COMPLETED, IN_PROGRESS, LessonProgress, TopicProgress
from app.progress.policy import Unlocks, compute_unlocks
from app.progress.schemas import LessonProgressOut, ProgressOut, TopicProgressOut


class ProgressService:
    def __init__(self, session: AsyncSession, content: ContentService) -> None:
        self._session = session
        self._content = content

    async def get_progress(self, user_id: uuid.UUID, *, unrestricted: bool = False) -> ProgressOut:
        """Status and unlock state of everything in the course.

        `unrestricted` is for admins: nothing is locked, and lessons and topics that
        are hidden from learners are listed too.
        """
        lesson_rows = {
            row.lesson_id: row
            for row in await self._session.scalars(
                select(LessonProgress).where(LessonProgress.user_id == user_id)
            )
        }
        topic_rows = {
            row.topic_id: row
            for row in await self._session.scalars(
                select(TopicProgress).where(TopicProgress.user_id == user_id)
            )
        }
        structure = self._content.structure(include_retired=unrestricted)
        unlocks = (
            _everything(structure)
            if unrestricted
            else compute_unlocks(
                structure,
                {key for key, row in lesson_rows.items() if row.status == COMPLETED},
                {key for key, row in topic_rows.items() if row.status == COMPLETED},
            )
        )

        lessons: dict[str, LessonProgressOut] = {}
        topics: dict[str, TopicProgressOut] = {}
        for topic in structure.topics:
            topic_row = topic_rows.get(topic.id)
            started = any(lesson in lesson_rows for lesson in topic.lessons)
            topics[topic.id] = TopicProgressOut(
                status=topic_row.status
                if topic_row
                else (IN_PROGRESS if started else "not_started"),
                unlocked=topic.id in unlocks.topics,
                check_unlocked=topic.id in unlocks.checks,
                best_score=topic_row.best_score if topic_row else None,
            )
            for lesson in topic.lessons:
                lesson_row = lesson_rows.get(lesson)
                lessons[lesson] = LessonProgressOut(
                    status=lesson_row.status if lesson_row else "not_started",
                    unlocked=lesson in unlocks.lessons,
                    last_step=lesson_row.last_step if lesson_row else 0,
                    best_score=lesson_row.best_score if lesson_row else None,
                )
        return ProgressOut(lessons=lessons, topics=topics)

    async def unlocks(self, user_id: uuid.UUID) -> Unlocks:
        completed = await self._session.scalars(
            select(LessonProgress.lesson_id).where(
                LessonProgress.user_id == user_id, LessonProgress.status == COMPLETED
            )
        )
        passed = await self._session.scalars(
            select(TopicProgress.topic_id).where(
                TopicProgress.user_id == user_id, TopicProgress.status == COMPLETED
            )
        )
        return compute_unlocks(self._content.structure(), set(completed), set(passed))

    async def require_lesson_unlocked(
        self, user_id: uuid.UUID, lesson_id: str, *, unrestricted: bool = False
    ) -> None:
        if unrestricted:
            return
        if lesson_id not in (await self.unlocks(user_id)).lessons:
            raise ForbiddenError("this lesson is still locked", code="locked")

    async def require_check_unlocked(
        self, user_id: uuid.UUID, topic_id: str, *, unrestricted: bool = False
    ) -> None:
        if unrestricted:
            return
        if topic_id not in (await self.unlocks(user_id)).checks:
            raise ForbiddenError("complete all lessons of the topic first", code="locked")

    async def set_position(
        self, user_id: uuid.UUID, lesson_id: str, step_index: int, *, unrestricted: bool = False
    ) -> None:
        """Remember the furthest step reached in a lesson."""
        lesson = self._content.lesson(lesson_id)
        await self.require_lesson_unlocked(user_id, lesson_id, unrestricted=unrestricted)
        step_index = min(step_index, len(lesson.steps) - 1)
        statement = insert(LessonProgress).values(
            user_id=user_id, lesson_id=lesson_id, status=IN_PROGRESS, last_step=step_index
        )
        await self._session.execute(
            statement.on_conflict_do_update(
                index_elements=[LessonProgress.user_id, LessonProgress.lesson_id],
                set_={
                    "last_step": func.greatest(
                        LessonProgress.last_step, statement.excluded.last_step
                    ),
                    "updated_at": utcnow(),
                },
            )
        )
        await self._session.commit()

    async def record_lesson_test(
        self, user_id: uuid.UUID, lesson_id: str, score: float, passed: bool
    ) -> None:
        """Merge a test result into lesson progress. The caller commits."""
        await self._record(LessonProgress, "lesson_id", user_id, lesson_id, score, passed)

    async def record_topic_check(
        self, user_id: uuid.UUID, topic_id: str, score: float, passed: bool
    ) -> None:
        """Merge a check result into topic progress. The caller commits."""
        await self._record(TopicProgress, "topic_id", user_id, topic_id, score, passed)

    async def _record(
        self,
        model: type[LessonProgress] | type[TopicProgress],
        id_name: str,
        user_id: uuid.UUID,
        target_id: str,
        score: float,
        passed: bool,
    ) -> None:
        now = utcnow()
        statement = insert(model).values(
            {
                "user_id": user_id,
                id_name: target_id,
                "status": COMPLETED if passed else IN_PROGRESS,
                "best_score": score,
                "completed_at": now if passed else None,
            }
        )
        excluded = statement.excluded
        await self._session.execute(
            statement.on_conflict_do_update(
                index_elements=["user_id", id_name],
                set_={
                    "status": case((model.status == COMPLETED, COMPLETED), else_=excluded.status),
                    "best_score": func.greatest(
                        func.coalesce(model.best_score, 0.0), excluded.best_score
                    ),
                    "completed_at": func.coalesce(model.completed_at, excluded.completed_at),
                    "updated_at": now,
                },
            )
        )


def _everything(structure: CourseStructure) -> Unlocks:
    return Unlocks(
        topics=frozenset(topic.id for topic in structure.topics),
        lessons=frozenset(lesson for topic in structure.topics for lesson in topic.lessons),
        checks=frozenset(topic.id for topic in structure.topics),
    )


def get_progress_service(session: SessionDep, content: ContentDep) -> ProgressService:
    return ProgressService(session, content)


ProgressServiceDep = Annotated[ProgressService, Depends(get_progress_service)]
