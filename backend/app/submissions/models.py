from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, utcnow

AUTO = "auto"
MANUAL = "manual"


class Submission(Base):
    """One finished attempt, sent to one teacher."""

    __tablename__ = "submissions"
    __table_args__ = (
        # An attempt reaches a teacher once, however often it is sent.
        UniqueConstraint("attempt_id", "teacher_id"),
        CheckConstraint(f"mode IN ('{AUTO}', '{MANUAL}')", name="known_mode"),
        Index("ix_submissions_teacher_created", "teacher_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    attempt_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("attempts.id", ondelete="CASCADE"), index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    teacher_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # auto: it was a test of the teacher's private content; manual: the student chose to send it.
    mode: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    reviewed_at: Mapped[datetime | None] = mapped_column(default=None)
    # What the teacher wrote back.
    comment: Mapped[str | None] = mapped_column(Text, default=None)
