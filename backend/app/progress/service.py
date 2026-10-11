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

from app.content.access import Root, require_view, walks_freely
from app.content.catalog_store import COURSE
from app.content.reader import ContentReader, ReaderDep
from app.content.service import CourseContent, CourseStructure, Scope
from app.core.authz import Subject
from app.core.db import SessionDep, utcnow
from app.core.errors import ForbiddenError
from app.progress.models import COMPLETED, IN_PROGRESS, LessonProgress, TopicProgress
from app.progress.policy import Unlocks, compute_unlocks
from app.progress.schemas import LessonProgressOut, ProgressOut, TopicProgressOut


class ProgressService:
    def __init__(self, session: AsyncSession, reader: ContentReader) -> None:
        self._session = session
        self._reader = reader

    async def course_progress(self, subject: Subject, course_id: str) -> ProgressOut:
        """Status and unlock state of everything in a course.

        For its author nothing is locked, and lessons and topics that are hidden
        from learners are listed too.
        """
        root = await self._reader.course_root(course_id)
        require_view(subject, root)
        content = await self._reader.course(root)
        freely = walks_freely(subject, root)
        user_id = subject.id

        structure = content.structure(include_retired=freely)
        lesson_ids = [lesson for topic in structure.topics for lesson in topic.lessons]
        topic_ids = [topic.id for topic in structure.topics]
        lesson_rows = {
            row.lesson_id: row
            for row in await self._session.scalars(
                select(LessonProgress).where(
                    LessonProgress.user_id == user_id, LessonProgress.lesson_id.in_(lesson_ids)
                )
            )
        }
        topic_rows = {
            row.topic_id: row
            for row in await self._session.scalars(
                select(TopicProgress).where(
                    TopicProgress.user_id == user_id, TopicProgress.topic_id.in_(topic_ids)
                )
            )
        }
        unlocks = (
            _everything(structure)
            if freely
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
                lessons[lesson] = _lesson_progress(
                    lesson_rows.get(lesson), lesson in unlocks.lessons
                )
        return ProgressOut(lessons=lessons, topics=topics)

    async def lesson_progress(self, subject: Subject, lesson_id: str) -> LessonProgressOut:
        """Progress in one lesson, wherever it lives: in a course or on its own."""
        root = await self._reader.lesson_root(lesson_id)
        require_view(subject, root)
        content = await self._reader.load(root)
        row = await self._session.get(LessonProgress, (subject.id, lesson_id))
        return _lesson_progress(row, await self._lesson_open(subject, root, content, lesson_id))

    async def unlocks(self, user_id: uuid.UUID, course: CourseContent) -> Unlocks:
        structure = course.structure()
        lesson_ids = [lesson for topic in structure.topics for lesson in topic.lessons]
        completed = await self._session.scalars(
            select(LessonProgress.lesson_id).where(
                LessonProgress.user_id == user_id,
                LessonProgress.status == COMPLETED,
                LessonProgress.lesson_id.in_(lesson_ids),
            )
        )
        passed = await self._session.scalars(
            select(TopicProgress.topic_id).where(
                TopicProgress.user_id == user_id,
                TopicProgress.status == COMPLETED,
                TopicProgress.topic_id.in_([topic.id for topic in structure.topics]),
            )
        )
        return compute_unlocks(structure, set(completed), set(passed))

    async def _lesson_open(
        self, subject: Subject, root: Root, content: Scope, lesson_id: str
    ) -> bool:
        # A lesson that stands alone has no order to wait for: seeing it is enough.
        if root.kind != COURSE or walks_freely(subject, root):
            return True
        assert isinstance(content, CourseContent)
        return lesson_id in (await self.unlocks(subject.id, content)).lessons

    async def require_lesson_open(
        self, subject: Subject, root: Root, content: Scope, lesson_id: str
    ) -> None:
        if not await self._lesson_open(subject, root, content, lesson_id):
            raise ForbiddenError("this lesson is still locked", code="locked")

    async def require_check_open(
        self, subject: Subject, root: Root, content: Scope, topic_id: str
    ) -> None:
        if walks_freely(subject, root):
            return
        assert isinstance(content, CourseContent)
        if topic_id not in (await self.unlocks(subject.id, content)).checks:
            raise ForbiddenError("complete all lessons of the topic first", code="locked")

    async def set_position(self, subject: Subject, lesson_id: str, step_index: int) -> None:
        """Remember the furthest step reached in a lesson."""
        root = await self._reader.lesson_root(lesson_id)
        require_view(subject, root)
        content = await self._reader.load(root)
        lesson = content.lesson(lesson_id)
        await self.require_lesson_open(subject, root, content, lesson_id)
        step_index = min(step_index, len(lesson.steps) - 1)
        statement = insert(LessonProgress).values(
            user_id=subject.id, lesson_id=lesson_id, status=IN_PROGRESS, last_step=step_index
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


def _lesson_progress(row: LessonProgress | None, unlocked: bool) -> LessonProgressOut:
    return LessonProgressOut(
        status=row.status if row else "not_started",
        unlocked=unlocked,
        last_step=row.last_step if row else 0,
        best_score=row.best_score if row else None,
    )


def get_progress_service(session: SessionDep, reader: ReaderDep) -> ProgressService:
    return ProgressService(session, reader)


ProgressServiceDep = Annotated[ProgressService, Depends(get_progress_service)]
