"""Storing what people report, telling the team, and the team's inbox."""

from __future__ import annotations

import logging
import uuid

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.core import metrics
from app.core.config import Settings
from app.core.db import Database, utcnow
from app.core.errors import NotFoundError
from app.core.notify import Notifier, NotifyError
from app.feedback.models import BUG, IDEA, Feedback
from app.feedback.schemas import FeedbackAuthorOut, FeedbackIn, FeedbackItemOut, FeedbackPageOut

logger = logging.getLogger(__name__)

MAX_PAGE = 50
_HEADINGS = {BUG: "🐞 An error", IDEA: "💡 An idea"}
# Roles that have no account to answer at: a guest, and a visitor without a session.
_NO_ADDRESS = {"guest", None}


async def submit(session: AsyncSession, data: FeedbackIn, user: User | None) -> Feedback:
    """Keep a message. An account is answered at its own address; somebody without one
    at the address they gave, if they gave one. Commits."""
    role = user.role if user is not None else None
    feedback = Feedback(
        kind=data.kind,
        message=data.message,
        page=data.page,
        contact=str(data.contact).lower() if data.contact and role in _NO_ADDRESS else "",
        locale=data.locale,
        user_id=user.id if user is not None else None,
        role=role,
    )
    session.add(feedback)
    await session.commit()
    metrics.FEEDBACK.labels(data.kind).inc()
    return feedback


def text_of(feedback: Feedback, author: User | None, settings: Settings) -> str:
    """The copy for the team's chat: plain text, what it is about first."""
    heading = _HEADINGS.get(feedback.kind, "✉️ A message")
    if author is not None and feedback.role not in _NO_ADDRESS:
        who = f"{author.display_name} <{author.email}> ({feedback.role})"
    else:
        who = "a guest" if feedback.role == "guest" else "a visitor without an account"
        if feedback.contact:
            who += f", answer at {feedback.contact}"
    lines = [f"{heading} · {settings.app_name}", "", feedback.message, ""]
    if feedback.page:
        lines.append(f"Page: {feedback.page}")
    lines += [f"From: {who}", f"Inbox: {settings.host_url('admin')}/feedback/inbox"]
    return "\n".join(lines)


async def notify(
    database: Database, notifier: Notifier, settings: Settings, feedback_id: uuid.UUID
) -> None:
    """Copy a stored message to the team's chat, after the answer to its writer.

    In a session of its own: the request's is closed by then. A failure is logged and
    left at that: the message is in the inbox whatever happens here.
    """
    async with database.session_factory() as session:
        found = (
            await session.execute(
                select(Feedback, User)
                .outerjoin(User, User.id == Feedback.user_id)
                .where(Feedback.id == feedback_id)
            )
        ).first()
        if found is None:
            return
        feedback, author = found
        try:
            await notifier.send(text_of(feedback, author, settings))
        except NotifyError:
            logger.exception("feedback %s was not copied to the team's chat", feedback_id)
            return
        await session.execute(
            update(Feedback).where(Feedback.id == feedback_id).values(notified_at=utcnow())
        )
        await session.commit()


def _item(feedback: Feedback, author: User | None) -> FeedbackItemOut:
    return FeedbackItemOut(
        id=feedback.id,
        created_at=feedback.created_at,
        kind=feedback.kind,
        message=feedback.message,
        page=feedback.page,
        contact=feedback.contact,
        locale=feedback.locale,
        author=FeedbackAuthorOut.model_validate(author) if author is not None else None,
        role=feedback.role,
        notified=feedback.notified_at is not None,
        handled_at=feedback.handled_at,
    )


async def inbox(
    session: AsyncSession, *, handled: bool | None, offset: int, limit: int
) -> FeedbackPageOut:
    """The newest first; `handled` None: all of them."""
    limit = min(limit, MAX_PAGE)
    statement = (
        select(Feedback, User)
        .outerjoin(User, User.id == Feedback.user_id)
        .order_by(Feedback.created_at.desc(), Feedback.id)
        .offset(offset)
        .limit(limit + 1)
    )
    if handled is not None:
        statement = statement.where(
            Feedback.handled_at.is_not(None) if handled else Feedback.handled_at.is_(None)
        )
    rows = (await session.execute(statement)).all()
    waiting = await session.scalar(
        select(func.count()).select_from(Feedback).where(Feedback.handled_at.is_(None))
    )
    return FeedbackPageOut(
        items=[_item(feedback, author) for feedback, author in rows[:limit]],
        next_cursor=offset + limit if len(rows) > limit else None,
        open=int(waiting or 0),
    )


async def set_handled(
    session: AsyncSession, feedback_id: uuid.UUID, handled: bool, actor: User
) -> FeedbackItemOut:
    """Mark a message handled, or open again. Commits."""
    feedback = await session.get(Feedback, feedback_id)
    if feedback is None:
        raise NotFoundError("no such message", code="feedback_not_found")
    feedback.handled_at = utcnow() if handled else None
    feedback.handled_by = actor.id if handled else None
    await session.commit()
    author = await session.get(User, feedback.user_id) if feedback.user_id else None
    return _item(feedback, author)


async def adopt_feedback(session: AsyncSession, guest_id: uuid.UUID, user_id: uuid.UUID) -> None:
    """What a guest wrote becomes the account's, which it signed in to (auth/guests.py).
    Registered with `auth.hooks.on_guest_merged`. Does not commit."""
    await session.execute(
        update(Feedback).where(Feedback.user_id == guest_id).values(user_id=user_id)
    )
