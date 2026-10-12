"""Access to private content, given by its author to particular accounts.

A grant names a root (a course, or a lesson that stands alone) and an account.
It is all that lets anyone but the author see private content, apart from a
moderator reading something under review. Who may be given access (the author's
own students) is decided where grants are handed out, in the teaching module;
here they are only stored and looked up.

Only a teacher opens private work to others. That is kept where grants are made
and where roles change: an author who stops being a teacher loses their students,
and the grants with them (`teaching.links_follow_the_role`). A grant that exists
therefore counts, and nothing here asks about roles.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.content.address import ID_LENGTH
from app.content.catalog_store import COURSE, CourseRow, LessonRow
from app.core.db import Base, utcnow


class AccessGrant(Base):
    __tablename__ = "access_grants"
    __table_args__ = (
        # A grant is for a course or for a standalone lesson, never both or neither.
        CheckConstraint("(course_id IS NULL) <> (lesson_id IS NULL)", name="one_resource"),
        Index(
            "uq_access_grants_course_student",
            "course_id",
            "student_id",
            unique=True,
            postgresql_where=text("course_id IS NOT NULL"),
        ),
        Index(
            "uq_access_grants_lesson_student",
            "lesson_id",
            "student_id",
            unique=True,
            postgresql_where=text("lesson_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    course_id: Mapped[str | None] = mapped_column(
        String(ID_LENGTH), ForeignKey("courses.id", ondelete="CASCADE"), default=None
    )
    lesson_id: Mapped[str | None] = mapped_column(
        String(ID_LENGTH), ForeignKey("lessons.id", ondelete="CASCADE"), default=None
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    granted_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


def _resource(kind: str, key: str) -> tuple[object, object]:
    """The column a root of this kind is stored in, and the one that must be empty."""
    return (
        (AccessGrant.course_id == key, AccessGrant.lesson_id.is_(None))
        if kind == COURSE
        else (AccessGrant.lesson_id == key, AccessGrant.course_id.is_(None))
    )


async def has_grant(session: AsyncSession, kind: str, key: str, student_id: uuid.UUID) -> bool:
    """Whether the author gave this account access to the root."""
    found = await session.scalar(
        select(AccessGrant.id).where(
            *_resource(kind, key),  # type: ignore[arg-type]
            AccessGrant.student_id == student_id,
        )
    )
    return found is not None


async def granted_students(session: AsyncSession, kind: str, key: str) -> list[uuid.UUID]:
    rows = await session.scalars(
        select(AccessGrant.student_id)
        .where(*_resource(kind, key))  # type: ignore[arg-type]
        .order_by(AccessGrant.created_at, AccessGrant.id)
    )
    return list(rows)


async def set_grants(
    session: AsyncSession,
    kind: str,
    key: str,
    student_ids: Iterable[uuid.UUID],
    granted_by: uuid.UUID,
) -> None:
    """Make the accounts with access to a root exactly these. The caller commits."""
    wanted = set(student_ids)
    held = set(await granted_students(session, kind, key))
    if held - wanted:
        await session.execute(
            delete(AccessGrant).where(
                *_resource(kind, key),  # type: ignore[arg-type]
                AccessGrant.student_id.in_(held - wanted),
            )
        )
    for student_id in wanted - held:
        session.add(
            AccessGrant(
                course_id=key if kind == COURSE else None,
                lesson_id=None if kind == COURSE else key,
                student_id=student_id,
                granted_by=granted_by,
            )
        )


async def revoke_from_student(session: AsyncSession, student_id: uuid.UUID) -> None:
    """Take back everything anybody shared with one account. The caller commits."""
    await session.execute(delete(AccessGrant).where(AccessGrant.student_id == student_id))


async def revoke_by_owner(session: AsyncSession, owner_id: uuid.UUID) -> None:
    """Take back everything one author shared with anybody. The caller commits."""
    courses = select(CourseRow.id).where(CourseRow.owner_id == owner_id)
    lessons = select(LessonRow.id).where(LessonRow.owner_id == owner_id)
    await session.execute(
        delete(AccessGrant).where(
            AccessGrant.course_id.in_(courses) | AccessGrant.lesson_id.in_(lessons)
        )
    )


async def revoke_between(session: AsyncSession, owner_id: uuid.UUID, student_id: uuid.UUID) -> None:
    """Take back everything one author shared with one account. The caller commits.

    Used when the two are no longer teacher and student: access was given because
    of that link and ends with it.
    """
    courses = select(CourseRow.id).where(CourseRow.owner_id == owner_id)
    lessons = select(LessonRow.id).where(LessonRow.owner_id == owner_id)
    await session.execute(
        delete(AccessGrant).where(
            AccessGrant.student_id == student_id,
            AccessGrant.course_id.in_(courses) | AccessGrant.lesson_id.in_(lessons),
        )
    )
