from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, utcnow

BUG = "bug"
IDEA = "idea"
OTHER = "other"
KINDS: tuple[str, ...] = (BUG, IDEA, OTHER)


class Feedback(Base):
    """One message to the team.

    Who wrote it is kept as it was then: the account (gone with it, if it goes) and its
    role, or nobody for a visitor, who may leave an address to be answered at. The
    page it was written from says where the problem is.
    """

    __tablename__ = "feedback"
    __table_args__ = (CheckConstraint("kind IN ('bug', 'idea', 'other')", name="known_kind"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    kind: Mapped[str] = mapped_column(String(16))
    message: Mapped[str] = mapped_column(Text)
    # The address of the page, as the browser had it: where to look.
    page: Mapped[str] = mapped_column(String(500), default="")
    # An address to answer at, given by somebody without an account; an account's is its own.
    contact: Mapped[str] = mapped_column(String(254), default="")
    locale: Mapped[str] = mapped_column(String(8), default="en")
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None, index=True
    )
    # The writer's role at the time: None for a visitor without a session.
    role: Mapped[str | None] = mapped_column(String(16), default=None)
    # When the copy reached the chat; None: not (yet), it is in the inbox all the same.
    notified_at: Mapped[datetime | None] = mapped_column(default=None)
    handled_at: Mapped[datetime | None] = mapped_column(default=None)
    handled_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
