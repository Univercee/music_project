"""Teaching use cases: invitations, the teacher-student link, sharing private content."""

from __future__ import annotations

import secrets
import uuid
from datetime import timedelta
from typing import Annotated

from fastapi import Depends
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import SettingsDep
from app.auth.models import User
from app.content.access import require_edit
from app.content.catalog_store import COURSE
from app.content.grants import (
    granted_students,
    revoke_between,
    revoke_by_owner,
    revoke_from_student,
    set_grants,
)
from app.content.reader import ContentReader, ReaderDep
from app.core.authz import ROLE_STUDENT, ROLE_TEACHER, Subject
from app.core.config import Settings
from app.core.db import SessionDep, utcnow
from app.core.errors import ConflictError, NotFoundError, UnprocessableError
from app.teaching.models import TeacherInvite, TeacherStudent
from app.teaching.schemas import (
    GrantsOut,
    InviteOut,
    InvitePreviewOut,
    PersonOut,
    StudentOut,
    TeacherOut,
)

# Letters and digits that are not mistaken for one another when read aloud or typed.
_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
_CODE_LENGTH = 12
MAX_ACTIVE_INVITES = 20


def new_code() -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(_CODE_LENGTH))


def _invite_out(invite: TeacherInvite) -> InviteOut:
    return InviteOut(
        code=invite.code,
        created_at=invite.created_at,
        expires_at=invite.expires_at,
    )


def _works(now: object) -> tuple[object, ...]:
    """Conditions of an invitation that can be used right now: not revoked, not used
    by anybody yet, not expired."""
    return (
        TeacherInvite.revoked_at.is_(None),
        TeacherInvite.accepted_at.is_(None),
        TeacherInvite.expires_at > now,
    )


class TeachingService:
    def __init__(self, session: AsyncSession, reader: ContentReader, settings: Settings) -> None:
        self._session = session
        self._reader = reader
        self._settings = settings

    # ------------------------------------------------------------------ invitations

    async def create_invite(self, teacher_id: uuid.UUID) -> InviteOut:
        """Make an invitation for one student. It works for a week."""
        if len(await self._active_invites(teacher_id)) >= MAX_ACTIVE_INVITES:
            raise ConflictError(
                "revoke an invitation before making another", code="too_many_invites"
            )
        now = utcnow()
        invite = TeacherInvite(
            code=new_code(),
            teacher_id=teacher_id,
            created_at=now,
            expires_at=now + timedelta(days=self._settings.invite_ttl_days),
        )
        self._session.add(invite)
        await self._session.commit()
        return _invite_out(invite)

    async def invites(self, teacher_id: uuid.UUID) -> list[InviteOut]:
        """Invitations that still work, newest first."""
        return [_invite_out(invite) for invite in await self._active_invites(teacher_id)]

    async def _active_invites(self, teacher_id: uuid.UUID) -> list[TeacherInvite]:
        now = utcnow()
        rows = await self._session.scalars(
            select(TeacherInvite)
            .where(TeacherInvite.teacher_id == teacher_id, *_works(now))  # type: ignore[arg-type]
            .order_by(TeacherInvite.created_at.desc(), TeacherInvite.code)
        )
        return list(rows)

    async def revoke_invite(self, teacher_id: uuid.UUID, code: str) -> None:
        """Stop a code that nobody has used from working."""
        revoked = await self._session.execute(
            update(TeacherInvite)
            .where(
                TeacherInvite.code == code,
                TeacherInvite.teacher_id == teacher_id,
                TeacherInvite.revoked_at.is_(None),
                TeacherInvite.accepted_at.is_(None),
            )
            .values(revoked_at=utcnow())
            .returning(TeacherInvite.code)
        )
        if revoked.first() is None:
            raise NotFoundError("not found", code="invite_not_found")
        await self._session.commit()

    async def _usable(self, code: str) -> TeacherInvite:
        """An invitation that works right now. One that is revoked, expired, used
        already or never existed gets the same answer."""
        invite: TeacherInvite | None = await self._session.scalar(
            select(TeacherInvite).where(
                TeacherInvite.code == code.strip().lower(),
                *_works(utcnow()),  # type: ignore[arg-type]
            )
        )
        if invite is None:
            raise _no_invite()
        return invite

    async def preview(self, viewer_id: uuid.UUID, code: str) -> InvitePreviewOut:
        invite = await self._usable(code)
        teacher = await self._session.get(User, invite.teacher_id)
        if teacher is None:
            raise NotFoundError("not found", code="invite_not_found")
        return InvitePreviewOut(
            teacher=PersonOut(id=teacher.id, name=teacher.display_name),
            joined=await self._linked(teacher.id, viewer_id),
        )

    async def accept(self, student_id: uuid.UUID, code: str) -> TeacherOut:
        """Become the student of whoever made the invitation, which is then spent.

        One invitation, one student: of two who open the same link, the first
        joins and the second is told it does not work. A student of that teacher
        already is told so, and the invitation is left for somebody else.
        """
        invite = await self._usable(code)
        teacher_id = invite.teacher_id
        if not await self._linked(teacher_id, student_id):
            now = utcnow()
            # Spent in one statement: two students racing for it cannot both win.
            spent = await self._session.scalar(
                update(TeacherInvite)
                .where(TeacherInvite.code == invite.code, *_works(now))  # type: ignore[arg-type]
                .values(accepted_at=now, accepted_by=student_id)
                .returning(TeacherInvite.code)
            )
            if spent is None:
                await self._session.rollback()
                raise _no_invite()
            await self._session.execute(
                insert(TeacherStudent)
                .values(teacher_id=teacher_id, student_id=student_id, created_at=now)
                .on_conflict_do_nothing()
            )
            await self._session.commit()
        [teacher] = [t for t in await self.teachers(student_id) if t.id == teacher_id]
        return teacher

    # ------------------------------------------------------------------------ links

    async def _linked(self, teacher_id: uuid.UUID, student_id: uuid.UUID) -> bool:
        return await self._session.get(TeacherStudent, (teacher_id, student_id)) is not None

    async def students(self, teacher_id: uuid.UUID) -> list[StudentOut]:
        rows = await self._session.execute(
            select(User.id, User.display_name, User.email, TeacherStudent.created_at)
            .join(TeacherStudent, TeacherStudent.student_id == User.id)
            .where(TeacherStudent.teacher_id == teacher_id)
            .order_by(User.display_name, User.email)
        )
        return [
            StudentOut(id=key, name=name, email=email, since=since)
            for key, name, email, since in rows
        ]

    async def teachers(self, student_id: uuid.UUID) -> list[TeacherOut]:
        rows = await self._session.execute(
            select(User.id, User.display_name, TeacherStudent.created_at)
            .join(TeacherStudent, TeacherStudent.teacher_id == User.id)
            .where(TeacherStudent.student_id == student_id)
            .order_by(User.display_name, User.id)
        )
        return [TeacherOut(id=key, name=name, since=since) for key, name, since in rows]

    async def end_link(self, teacher_id: uuid.UUID, student_id: uuid.UUID) -> None:
        """End the link, from either side. What the teacher shared with the student
        was shared because of it, and is taken back in the same step."""
        ended = await self._session.execute(
            delete(TeacherStudent)
            .where(TeacherStudent.teacher_id == teacher_id, TeacherStudent.student_id == student_id)
            .returning(TeacherStudent.student_id)
        )
        if ended.first() is None:
            raise NotFoundError("not found", code="link_not_found")
        await revoke_between(self._session, teacher_id, student_id)
        await self._session.commit()

    # ----------------------------------------------------------------------- grants

    async def _own_root(self, author: Subject, kind: str, key: str) -> None:
        """Only the author shares their content; for anyone else it is refused or absent."""
        root = (
            await self._reader.course_root(key)
            if kind == COURSE
            else await self._reader.lesson_root(key)
        )
        if root.kind != kind:
            # A lesson of a course is shared with its course, not on its own.
            raise NotFoundError("not found", code=f"{kind}_not_found")
        require_edit(author, root)

    async def grants(self, author: Subject, kind: str, key: str) -> GrantsOut:
        await self._own_root(author, kind, key)
        return GrantsOut(student_ids=await granted_students(self._session, kind, key))

    async def set_grants(
        self, author: Subject, kind: str, key: str, student_ids: list[uuid.UUID]
    ) -> GrantsOut:
        """Make the students with access exactly these. They must be the author's own."""
        await self._own_root(author, kind, key)
        wanted = set(student_ids)
        own = {student.id for student in await self.students(author.id)}
        if wanted - own:
            raise UnprocessableError(
                "access can be given to your own students only",
                code="not_your_student",
                details={"studentIds": sorted(str(key) for key in wanted - own)},
            )
        await set_grants(self._session, kind, key, wanted, author.id)
        await self._session.commit()
        return GrantsOut(student_ids=await granted_students(self._session, kind, key))


def _no_invite() -> NotFoundError:
    return NotFoundError(
        "this invitation does not work: ask for a new one", code="invite_not_found"
    )


async def links_follow_the_role(
    session: AsyncSession, user_id: uuid.UUID, previous: str, role: str
) -> None:
    """A hook for `auth.hooks`: what an account held as a student or as a teacher
    ends when it stops being one. The caller commits.

    No longer a student: it has no teachers, and nothing is shared with it. No
    longer a teacher: it has no students, nothing of its own is shared with
    anybody, and its invitations stop working.
    """
    if previous == ROLE_STUDENT and role != ROLE_STUDENT:
        await session.execute(delete(TeacherStudent).where(TeacherStudent.student_id == user_id))
        await revoke_from_student(session, user_id)
    if previous == ROLE_TEACHER and role != ROLE_TEACHER:
        await session.execute(delete(TeacherStudent).where(TeacherStudent.teacher_id == user_id))
        await revoke_by_owner(session, user_id)
        await session.execute(
            update(TeacherInvite)
            .where(TeacherInvite.teacher_id == user_id, TeacherInvite.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )


def get_teaching_service(
    session: SessionDep, reader: ReaderDep, settings: SettingsDep
) -> TeachingService:
    return TeachingService(session, reader, settings)


TeachingDep = Annotated[TeachingService, Depends(get_teaching_service)]
