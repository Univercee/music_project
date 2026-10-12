"""Progress rows refer to topics and lessons by id, which is their address. Content is
stored as documents, so there are no foreign keys to it; these ids are immutable
instead: the editor never deletes a topic or a lesson, and nothing renames one."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.content.address import ID_LENGTH
from app.core.db import Base, utcnow

IN_PROGRESS = "in_progress"
COMPLETED = "completed"


class LessonProgress(Base):
    __tablename__ = "lesson_progress"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    lesson_id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    status: Mapped[str] = mapped_column(String(16), default=IN_PROGRESS)
    # Furthest step reached, used to resume.
    last_step: Mapped[int] = mapped_column(default=0)
    best_score: Mapped[float | None] = mapped_column(default=None)
    completed_at: Mapped[datetime | None] = mapped_column(default=None)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)


class TopicProgress(Base):
    __tablename__ = "topic_progress"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    topic_id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    status: Mapped[str] = mapped_column(String(16), default=IN_PROGRESS)
    best_score: Mapped[float | None] = mapped_column(default=None)
    completed_at: Mapped[datetime | None] = mapped_column(default=None)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)
