from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, utcnow

STUDENT = "student"
TEACHER = "teacher"
AUDIENCES: tuple[str, ...] = (STUDENT, TEACHER)


class HelpArticle(Base):
    """One article of the documentation in one language.

    An article is its slug; each language it is written in is a row. Whom it is
    for and where it stands in the list belong to the article, so every row of a
    slug carries the same audience and position.
    """

    __tablename__ = "help_articles"
    __table_args__ = (CheckConstraint("audience IN ('student', 'teacher')", name="known_audience"),)

    slug: Mapped[str] = mapped_column(String(64), primary_key=True)
    locale: Mapped[str] = mapped_column(String(8), primary_key=True)
    audience: Mapped[str] = mapped_column(String(16))
    position: Mapped[int] = mapped_column(default=0)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    # Counts saves of this row: an edit that started from an older one is refused.
    version: Mapped[int] = mapped_column(default=1)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
