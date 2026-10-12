from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, ForeignKey, Identity, Index, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.content.address import ID_LENGTH
from app.core.db import Base, utcnow

# The address of a lesson, a separator, and the id of a step.
TARGET_LENGTH = ID_LENGTH + 1 + 64

IN_PROGRESS = "in_progress"
FINISHED = "finished"
ABANDONED = "abandoned"


class Attempt(Base):
    __tablename__ = "attempts"
    __table_args__ = (
        # At most one open attempt per learner and target. Starting is "get or create",
        # and this index is what makes that safe when two replicas race.
        Index(
            "uq_attempts_one_open",
            "user_id",
            "kind",
            "target_id",
            unique=True,
            postgresql_where=text("status = 'in_progress'"),
        ),
        # A learner's history, newest first.
        Index("ix_attempts_user_finished", "user_id", "finished_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(16))
    # The address of a lesson or of a topic; for practice, of a lesson and then the
    # step: "author/course/lesson/step".
    target_id: Mapped[str] = mapped_column(String(TARGET_LENGTH))
    # The course, or the standalone lesson, the target belongs to. Null on attempts
    # written by the release before courses had owners.
    root_kind: Mapped[str | None] = mapped_column(String(16), default=None)
    root_id: Mapped[str | None] = mapped_column(String(ID_LENGTH), default=None)
    content_version: Mapped[str] = mapped_column(String(32))
    seed: Mapped[int] = mapped_column(BigInteger)
    # Exercise specs exactly as generated, solutions included. Never sent to the client.
    items: Mapped[list[Any]]
    # The texts those specs refer to, per language, as they read when the attempt began:
    # {locale: {key: text}}. Content can be edited while an attempt is open.
    texts: Mapped[dict[str, Any]] = mapped_column(default=dict, server_default=text("'{}'"))
    feedback_mode: Mapped[str] = mapped_column(String(16))
    pass_score: Mapped[float]
    status: Mapped[str] = mapped_column(String(16), default=IN_PROGRESS)
    score: Mapped[float | None] = mapped_column(default=None)
    passed: Mapped[bool | None] = mapped_column(default=None)
    started_at: Mapped[datetime] = mapped_column(default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(default=None)


class AttemptAnswer(Base):
    """The latest answer to one item of an attempt."""

    __tablename__ = "attempt_answers"
    __table_args__ = (UniqueConstraint("attempt_id", "item_index"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    attempt_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("attempts.id", ondelete="CASCADE"))
    item_index: Mapped[int]
    answer: Mapped[dict[str, Any]]
    score: Mapped[float]
    is_correct: Mapped[bool]
    details: Mapped[dict[str, Any]] = mapped_column(default=dict)
    tries: Mapped[int] = mapped_column(default=1)
    # Key of the request that produced this row; a retry with the same key is a no-op.
    idempotency_key: Mapped[str | None] = mapped_column(String(64), default=None)
    answered_at: Mapped[datetime] = mapped_column(default=utcnow)
