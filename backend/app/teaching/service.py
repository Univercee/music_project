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

from app.auth.models import User
from app.content.access import require_edit
from app.content.catalog_store import COURSE
from app.content.grants import granted_students, revoke_between, set_grants
from app.content.reader import ContentReader, ReaderDep
from app.core.authz import Subject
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
        uses=invite.uses,
    )


class TeachingService:
    def __init__(self, session: AsyncSession, reader: ContentReader) -> None:
        self._session = session
        self._reader = reader

    # ------------------------------------------------------------------ invitations

    async def create_invite(self, teacher_id: uuid.UUID, expires_in_days: int | None) -> InviteOut:
        if len(await self._active_invites(teacher_id)) >= MAX_ACTIVE_INVITES:
            raise ConflictError(
                "revoke an invitation before making another", code="too_many_invites"
            )
        now = utcnow()
        invite = TeacherInvite(
            code=new_code(),
            teacher_id=teacher_id,
            created_at=now,
            expires_at=now + timedelta(days=expires_in_days) if expires_in_days else None,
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
            .where(
                TeacherInvite.teacher_id == teacher_id,
                TeacherInvite.revoked_at.is_(None),
                TeacherInvite.expires_at.is_(None) | (TeacherInvite.expires_at > now),
            )
            .order_by(TeacherInvite.created_at.desc(), TeacherInvite.code)
        )
        return list(rows)

    async def revoke_invite(self, teacher_id: uuid.UUID, code: str) -> None:
        """Stop a code from working. Those who joined through it stay students."""
        revoked = await self._session.execute(
            update(TeacherInvite)
            .where(
                TeacherInvite.code == code,
                TeacherInvite.teacher_id == teacher_id,
                TeacherInvite.revoked_at.is_(None),
            )
            .values(revoked_at=utcnow())
            .returning(TeacherInvite.code)
        )
        if revoked.first() is None:
            raise NotFoundError("not found", code="invite_not_found")
        await self._session.commit()

    async def _usable(self, code: str) -> TeacherInvite:
        """An invitation that works right now. One that is revoked, expired or never
        existed gets the same answer."""
        invite = await self._session.get(TeacherInvite, code.strip().lower())
        now = utcnow()
        if (
            invite is None
            or invite.revoked_at is not None
            or (invite.expires_at is not None and invite.expires_at <= now)
        ):
            raise NotFoundError(
                "this invitation does not work: ask for a new one", code="invite_not_found"
            )
        return invite

    async def preview(self, viewer_id: uuid.UUID, code: str) -> InvitePreviewOut:
        invite = await self._usable(code)
        teacher = await self._session.get(User, invite.teacher_id)
        if teacher is None:
            raise NotFoundError("not found", code="invite_not_found")
        return InvitePreviewOut(
            teacher=PersonOut(id=teacher.id, name=teacher.display_name),
            own=teacher.id == viewer_id,
            joined=await self._linked(teacher.id, viewer_id),
        )

    async def accept(self, student_id: uuid.UUID, code: str) -> TeacherOut:
        """Become the student of whoever made the invitation. Doing it twice changes nothing."""
        invite = await self._usable(code)
        if invite.teacher_id == student_id:
            raise ConflictError("this is your own invitation", code="own_invite")
        inserted = await self._session.execute(
            insert(TeacherStudent)
            .values(teacher_id=invite.teacher_id, student_id=student_id, created_at=utcnow())
            .on_conflict_do_nothing()
            .returning(TeacherStudent.created_at)
        )
        if inserted.first() is not None:
            invite.uses += 1
        await self._session.commit()
        [teacher] = [t for t in await self.teachers(student_id) if t.id == invite.teacher_id]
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


def get_teaching_service(session: SessionDep, reader: ReaderDep) -> TeachingService:
    return TeachingService(session, reader)


TeachingDep = Annotated[TeachingService, Depends(get_teaching_service)]
