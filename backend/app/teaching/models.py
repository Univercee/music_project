from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, utcnow


class TeacherInvite(Base):
    """An invitation to become a teacher's student. It works once: for the first
    student who accepts it, within a week of being made, unless it is revoked first."""

    __tablename__ = "teacher_invites"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    teacher_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None] = mapped_column(default=None)
    # 0 until somebody joins through it, 1 from then on: it works once. (A count, and
    # called so, because the release before this one let a code be used many times.)
    uses: Mapped[int] = mapped_column(default=0)


class TeacherStudent(Base):
    """One account is a student of another."""

    __tablename__ = "teacher_students"
    __table_args__ = (CheckConstraint("teacher_id <> student_id", name="not_own_student"),)

    teacher_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
