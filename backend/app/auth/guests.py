"""Guests: public lessons tried without an account.

Reading a public course or lesson needs nobody (see `auth.deps.MaybeUser`). Doing
something in it does: an attempt has an owner, so that nobody else answers it or reads
its solutions, and progress belongs to someone, so that a course opens in order. Who
does that without an account gets a guest: an account row with the `guest` role.

A guest is a row of `users` so that everything learners do works for it unchanged,
foreign keys and all. What makes it a guest:

- its address is made up, under `.invalid`, a top-level domain that never resolves:
  no mail is ever sent to it, and nobody can register it;
- its password is one that no password matches, so nobody signs in as it: its only
  way in is the session it was given, kept in the same cookie as any other;
- it counts as confirmed, so that the checks every request makes let it through,
  and the removal of registrations nobody finished leaves it alone.

When its owner signs in, or finishes a registration, in the same browser, what the
guest did moves into the account and the guest is removed (`merge_into`). A guest
that nobody uses for `guest_ttl_days` is removed with everything it did
(`purge_idle`), by the task that also removes expired registrations.
"""

from __future__ import annotations

import logging
import uuid
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.hooks import merge_hooks
from app.auth.models import UNUSABLE_PASSWORD, RefreshToken, User
from app.core import metrics
from app.core.authz import ROLE_GUEST
from app.core.db import utcnow

logger = logging.getLogger(__name__)

GUEST_NAME = "Guest"
_DOMAIN = "guest.invalid"


def is_guest(user: User) -> bool:
    return user.role == ROLE_GUEST


async def create(session: AsyncSession, locale: str) -> User:
    """A new guest. Commits."""
    guest_id = uuid.uuid4()
    guest = User(
        id=guest_id,
        email=f"{guest_id.hex}@{_DOMAIN}",
        password_hash=UNUSABLE_PASSWORD,
        display_name=GUEST_NAME,
        locale=locale,
        role=ROLE_GUEST,
        email_verified_at=utcnow(),
    )
    session.add(guest)
    await session.commit()
    metrics.GUESTS.labels("created").inc()
    return guest


async def merge_into(session: AsyncSession, guest_id: uuid.UUID, user_id: uuid.UUID) -> None:
    """Move what a guest did into an account, then remove the guest. Commits.

    What moves, and how, is up to the modules that keep it (`auth.hooks.on_guest_merged`):
    attempts become the account's (attempts/guests.py), progress is merged the way
    every progress write is, forward only (progress/guests.py). Whatever a hook leaves
    goes with the guest.
    """
    guest = await session.get(User, guest_id)
    if guest is None or not is_guest(guest) or guest_id == user_id:
        return

    for hook in merge_hooks():
        await hook(session, guest_id, user_id)

    # Its sessions, and anything a hook left, go with it.
    await session.execute(delete(User).where(User.id == guest_id))
    await session.commit()
    metrics.GUESTS.labels("merged").inc()


async def purge_idle(session: AsyncSession, ttl_days: int) -> int:
    """Remove the guests nobody has used for `ttl_days`, with what they did. Commits.

    A guest is used through its session, which is renewed every few minutes while a
    page is open; each renewal is a new row of `refresh_tokens`. So the newest of those
    says when it was last used. Safe to run from every replica at once.
    """
    cutoff = utcnow() - timedelta(days=ttl_days)
    recent = (
        select(RefreshToken.id)
        .where(RefreshToken.user_id == User.id, RefreshToken.created_at > cutoff)
        .exists()
    )
    removed = await session.execute(
        delete(User)
        .where(User.role == ROLE_GUEST, User.created_at < cutoff, ~recent)
        .returning(User.id)
    )
    count = len(removed.all())
    await session.commit()
    if count:
        metrics.GUESTS.labels("expired").inc(count)
        logger.info("removed %d guests nobody used for %d days", count, ttl_days)
    return count
