from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, utcnow

USER = "user"
COURSE = "course"
LESSON = "lesson"
TARGET_KINDS = (USER, COURSE, LESSON)

OPEN = "open"
RESOLVED = "resolved"

# What a case can end with. `lift` is recorded as a case of its own, opened and
# resolved at once: the block that an earlier case decided is taken back.
BLOCK = "block"
DISMISS = "dismiss"
LIFT = "lift"
DECISIONS = (BLOCK, DISMISS, LIFT)


class ModerationCase(Base):
    """One request to look at a user or at content, and what came of it.

    Cases are never changed after they are resolved and never deleted: together
    they are the history of what was done to a target, by whom and why.
    """

    __tablename__ = "moderation_cases"
    __table_args__ = (
        CheckConstraint(
            "target_kind IN ({})".format(", ".join(f"'{kind}'" for kind in TARGET_KINDS)),
            name="known_target_kind",
        ),
        CheckConstraint(f"status IN ('{OPEN}', '{RESOLVED}')", name="known_status"),
        CheckConstraint(
            "decision IS NULL OR decision IN ({})".format(
                ", ".join(f"'{decision}'" for decision in DECISIONS)
            ),
            name="known_decision",
        ),
        # A case is open exactly as long as it is undecided.
        CheckConstraint("(status = 'open') = (decision IS NULL)", name="open_means_undecided"),
        # One open case per target: a second report of the same thing joins the first.
        Index(
            "uq_moderation_cases_one_open",
            "target_kind",
            "target_id",
            unique=True,
            postgresql_where=text("status = 'open'"),
        ),
        Index("ix_moderation_cases_status_created", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    target_kind: Mapped[str] = mapped_column(String(16))
    # A user id, or the address of a course or of a standalone lesson.
    target_id: Mapped[str] = mapped_column(String(200))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default=OPEN)
    submitted_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    decision: Mapped[str | None] = mapped_column(String(16), default=None)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    decided_at: Mapped[datetime | None] = mapped_column(default=None)
    # What the deciding admin wrote; shown to the author or user it concerns.
    note: Mapped[str | None] = mapped_column(Text, default=None)
