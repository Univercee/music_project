"""Submission use cases: sending a result, the automatic kind, and the teacher's inbox."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.attempts.history import GRADED_KINDS, summary_of, titles_of
from app.attempts.models import FINISHED, Attempt
from app.attempts.service import AttemptService, AttemptServiceDep
from app.auth.models import User
from app.content.catalog_store import COURSE, PRIVATE, CourseRow, LessonRow
from app.core.authz import ROLE_GUEST
from app.core.db import SessionDep, utcnow
from app.core.errors import ConflictError, NotFoundError, UnprocessableError
from app.submissions.models import AUTO, MANUAL, Submission
from app.submissions.schemas import (
    AttemptSubmissionsOut,
    InboxDetailOut,
    InboxItemOut,
    InboxPageOut,
    MySubmissionOut,
    PersonOut,
    ReviewIn,
    SentOut,
)
from app.teaching.models import TeacherStudent

MAX_PAGE = 50


async def _root_of(session: AsyncSession, attempt: Attempt) -> tuple[uuid.UUID, str] | None:
    """The author and the visibility of what an attempt was a test of, if it still exists."""
    if attempt.root_kind is None or attempt.root_id is None:
        return None
    model: type[CourseRow] | type[LessonRow] = (
        CourseRow if attempt.root_kind == COURSE else LessonRow
    )
    row = (
        await session.execute(
            select(model.owner_id, model.visibility).where(model.id == attempt.root_id)
        )
    ).one_or_none()
    return (row[0], row[1]) if row else None


async def send_to_author(session: AsyncSession, attempt: Attempt) -> None:
    """A finished test of private content goes to its author by itself.

    Registered as a finish hook (see app/api.py): it runs inside the transaction
    that closes the attempt, so a result and its submission are saved together.
    The author taking their own test sends nothing to anybody.
    """
    if attempt.kind not in GRADED_KINDS:
        return
    root = await _root_of(session, attempt)
    if root is None:
        return
    owner_id, visibility = root
    if visibility != PRIVATE or owner_id == attempt.user_id:
        return
    # Guests see only what is public, so they never get here; and if one did, a guest
    # is nobody's student and nobody to read a result from.
    if await session.scalar(select(User.role).where(User.id == attempt.user_id)) == ROLE_GUEST:
        return
    await session.execute(
        insert(Submission)
        .values(
            id=uuid.uuid4(),
            attempt_id=attempt.id,
            student_id=attempt.user_id,
            teacher_id=owner_id,
            mode=AUTO,
            created_at=utcnow(),
        )
        .on_conflict_do_nothing()
    )


class SubmissionService:
    def __init__(self, session: AsyncSession, attempts: AttemptService) -> None:
        self._session = session
        self._attempts = attempts

    # ------------------------------------------------------------------ the learner

    async def _own_attempt(self, student_id: uuid.UUID, attempt_id: uuid.UUID) -> Attempt:
        attempt = await self._session.scalar(
            select(Attempt).where(Attempt.id == attempt_id, Attempt.user_id == student_id)
        )
        if attempt is None:
            raise NotFoundError("attempt not found", code="attempt_not_found")
        return attempt

    async def of_attempt(
        self, student_id: uuid.UUID, attempt_id: uuid.UUID
    ) -> AttemptSubmissionsOut:
        """Where an attempt of the asker went, and whether it can be sent further."""
        attempt = await self._own_attempt(student_id, attempt_id)
        root = await _root_of(self._session, attempt)
        private = root is not None and root[1] == PRIVATE
        sendable = attempt.status == FINISHED and attempt.kind in GRADED_KINDS
        return AttemptSubmissionsOut(
            automatic=private and sendable and root is not None and root[0] != student_id,
            can_send=sendable and not private,
            sent=await self._sent(attempt.id),
        )

    async def send(
        self, student_id: uuid.UUID, attempt_id: uuid.UUID, teacher_ids: list[uuid.UUID]
    ) -> AttemptSubmissionsOut:
        """Send a finished result to some of the asker's teachers. Sending again to
        the same teacher changes nothing."""
        attempt = await self._own_attempt(student_id, attempt_id)
        if attempt.status != FINISHED or attempt.kind not in GRADED_KINDS:
            raise ConflictError("only a finished test can be sent", code="not_finished")
        root = await _root_of(self._session, attempt)
        if root is not None and root[1] == PRIVATE:
            # Its author has it already; it is not the learner's to pass around.
            raise ConflictError(
                "results of private content go to its author by themselves",
                code="sent_automatically",
            )
        wanted = set(teacher_ids)
        own = set(
            await self._session.scalars(
                select(TeacherStudent.teacher_id).where(
                    TeacherStudent.student_id == student_id,
                    TeacherStudent.teacher_id.in_(wanted),
                )
            )
        )
        if wanted - own:
            raise UnprocessableError(
                "a result can be sent to your own teachers only",
                code="not_your_teacher",
                details={"teacherIds": sorted(str(key) for key in wanted - own)},
            )
        now = utcnow()
        for teacher_id in wanted:
            await self._session.execute(
                insert(Submission)
                .values(
                    id=uuid.uuid4(),
                    attempt_id=attempt.id,
                    student_id=student_id,
                    teacher_id=teacher_id,
                    mode=MANUAL,
                    created_at=now,
                )
                .on_conflict_do_nothing()
            )
        await self._session.commit()
        return await self.of_attempt(student_id, attempt_id)

    async def mine(self, student_id: uuid.UUID) -> list[MySubmissionOut]:
        """Everything the asker's attempts were sent to, newest first."""
        rows = await self._session.execute(
            select(Submission, User.display_name)
            .join(User, User.id == Submission.teacher_id)
            .where(Submission.student_id == student_id)
            .order_by(Submission.created_at.desc(), Submission.id)
            .limit(500)
        )
        return [
            MySubmissionOut(attempt_id=row.attempt_id, sent=_sent_out(row, name))
            for row, name in rows
        ]

    async def _sent(self, attempt_id: uuid.UUID) -> list[SentOut]:
        rows = await self._session.execute(
            select(Submission, User.display_name)
            .join(User, User.id == Submission.teacher_id)
            .where(Submission.attempt_id == attempt_id)
            .order_by(Submission.created_at, Submission.id)
        )
        return [_sent_out(row, name) for row, name in rows]

    # ------------------------------------------------------------------ the teacher

    async def inbox(
        self,
        teacher_id: uuid.UUID,
        *,
        locale: str,
        reviewed: bool | None,
        student_id: uuid.UUID | None,
        offset: int,
        limit: int,
    ) -> InboxPageOut:
        """Results sent to the teacher, newest first."""
        limit = min(limit, MAX_PAGE)
        statement = (
            select(Submission)
            .where(Submission.teacher_id == teacher_id)
            .order_by(Submission.created_at.desc(), Submission.id)
        )
        if reviewed is not None:
            statement = statement.where(
                Submission.reviewed_at.is_not(None)
                if reviewed
                else Submission.reviewed_at.is_(None)
            )
        if student_id is not None:
            statement = statement.where(Submission.student_id == student_id)
        rows = list(await self._session.scalars(statement.offset(offset).limit(limit + 1)))
        more = len(rows) > limit
        unreviewed = await self._session.scalar(
            select(func.count())
            .select_from(Submission)
            .where(Submission.teacher_id == teacher_id, Submission.reviewed_at.is_(None))
        )
        return InboxPageOut(
            items=await self._items(rows[:limit], locale),
            next_cursor=str(offset + limit) if more else None,
            unreviewed=unreviewed or 0,
        )

    async def _received(
        self, teacher_id: uuid.UUID, submission_id: uuid.UUID, *, lock: bool = False
    ) -> Submission:
        """A submission addressed to this teacher. One addressed to someone else does not exist."""
        statement = select(Submission).where(
            Submission.id == submission_id, Submission.teacher_id == teacher_id
        )
        if lock:
            statement = statement.with_for_update()
        row: Submission | None = await self._session.scalar(statement)
        if row is None:
            raise NotFoundError("not found", code="submission_not_found")
        return row

    async def detail(
        self, teacher_id: uuid.UUID, submission_id: uuid.UUID, lang: str | None, locale: str
    ) -> InboxDetailOut:
        """A received result with its questions, answers and solutions.

        Being sent the attempt is what lets a teacher read it: nobody else's
        attempts can be reached this way.
        """
        row = await self._received(teacher_id, submission_id)
        [item] = await self._items([row], locale)
        return InboxDetailOut(
            item=item, attempt=await self._attempts.view_for_reviewer(row.attempt_id, lang)
        )

    async def review(
        self, teacher_id: uuid.UUID, submission_id: uuid.UUID, data: ReviewIn, locale: str
    ) -> InboxItemOut:
        row = await self._received(teacher_id, submission_id, lock=True)
        if data.reviewed is not None:
            row.reviewed_at = (row.reviewed_at or utcnow()) if data.reviewed else None
        if data.comment is not None:
            row.comment = data.comment.strip() or None
        await self._session.commit()
        [item] = await self._items([row], locale)
        return item

    async def _items(self, rows: list[Submission], locale: str) -> list[InboxItemOut]:
        if not rows:
            return []
        attempts = {
            attempt.id: attempt
            for attempt in await self._session.scalars(
                select(Attempt).where(Attempt.id.in_([row.attempt_id for row in rows]))
            )
        }
        titles = await titles_of(self._session, list(attempts.values()), locale)
        names = dict(
            (
                await self._session.execute(
                    select(User.id, User.display_name).where(
                        User.id.in_({row.student_id for row in rows})
                    )
                )
            ).all()
        )
        return [
            InboxItemOut(
                id=row.id,
                student=PersonOut(id=row.student_id, name=names.get(row.student_id, "")),
                attempt=summary_of(attempts[row.attempt_id], titles[row.attempt_id]),
                mode=row.mode,
                created_at=row.created_at,
                reviewed_at=row.reviewed_at,
                comment=row.comment,
            )
            for row in rows
        ]


def _sent_out(row: Submission, teacher_name: str) -> SentOut:
    return SentOut(
        id=row.id,
        teacher=PersonOut(id=row.teacher_id, name=teacher_name),
        mode=row.mode,
        created_at=row.created_at,
        reviewed_at=row.reviewed_at,
        comment=row.comment,
    )


def get_submission_service(session: SessionDep, attempts: AttemptServiceDep) -> SubmissionService:
    return SubmissionService(session, attempts)


SubmissionDep = Annotated[SubmissionService, Depends(get_submission_service)]
