"""What was done to accounts, by whom: the journal of account management.

Every change an account manager makes (an account created, a role or a permission
changed, an account switched off, removed, made to choose a new password) is written
here in the same transaction as the change itself, so that neither exists without
the other. So are the changes made from the server (`scripts.roles`), with no actor.

The application only adds to the journal: nothing in it edits or removes an entry,
but the cleanup task, after a year (`forget_old`).
Addresses are kept as they were at the time, so an entry still says who it was about
after the account is gone. A copy of each entry goes to the team's chat
(core/notify.py) and to the log, which Loki keeps.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import ForeignKey, String, delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, utcnow

logger = logging.getLogger("app.audit")

# What happened. Stored as text: adding an action needs no migration.
ACCOUNT_CREATED = "account.created"
ROLE_CHANGED = "account.role_changed"
PERMISSIONS_CHANGED = "account.permissions_changed"
ACCOUNT_DISABLED = "account.disabled"
ACCOUNT_ENABLED = "account.enabled"
ACCOUNT_DELETED = "account.deleted"
PASSWORD_RESET = "account.password_reset"
SECOND_FACTOR_RESET = "account.second_factor_reset"
DATABASE_OPENED = "tools.database_opened"


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    # None: done from the server, by whoever has access to it.
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    actor_email: Mapped[str | None] = mapped_column(String(320), default=None)
    action: Mapped[str] = mapped_column(String(48))
    target_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None, index=True
    )
    target_email: Mapped[str | None] = mapped_column(String(320), default=None)
    details: Mapped[dict[str, Any]] = mapped_column(default=dict)
    # Where the request came from, as the gateway says (X-Forwarded-For).
    ip: Mapped[str | None] = mapped_column(String(45), default=None)


def describe(event: AuditEvent) -> str:
    """The entry in one line, for the chat and the log."""
    who = event.actor_email or "the server"
    whom = f" {event.target_email}" if event.target_email else ""
    details = ", ".join(f"{key}: {value}" for key, value in sorted(event.details.items()))
    return f"{who}: {event.action}{whom}" + (f" ({details})" if details else "")


def record(
    session: AsyncSession,
    action: str,
    *,
    actor: Any = None,
    target: Any = None,
    details: dict[str, Any] | None = None,
    ip: str | None = None,
) -> AuditEvent:
    """Add an entry to the session; it is written with the change it is about."""
    event = AuditEvent(
        action=action,
        actor_id=getattr(actor, "id", None),
        actor_email=getattr(actor, "email", None),
        target_id=getattr(target, "id", None),
        target_email=getattr(target, "email", None),
        details=details or {},
        ip=ip,
    )
    session.add(event)
    logger.info("audit: %s", describe(event), extra={"audit_action": action})
    return event


# How long an entry is kept: long enough to look back on a year of changes.
KEPT_FOR = timedelta(days=365)


async def forget_old(session: AsyncSession) -> int:
    """Remove the entries older than `KEPT_FOR` (by the cleanup task, never on request).
    Returns how many went. Commits."""
    removed = await session.execute(
        delete(AuditEvent).where(AuditEvent.at < utcnow() - KEPT_FOR).returning(AuditEvent.id)
    )
    count = len(removed.all())
    await session.commit()
    return count


async def page(
    session: AsyncSession, *, before: datetime | None, limit: int
) -> tuple[list[AuditEvent], datetime | None]:
    """The newest entries first; `before` is the time of the last one of the page before."""
    statement = select(AuditEvent).order_by(AuditEvent.at.desc()).limit(limit + 1)
    if before is not None:
        statement = statement.where(AuditEvent.at < before)
    events = list(await session.scalars(statement))
    more = len(events) > limit
    events = events[:limit]
    return events, events[-1].at if more and events else None
