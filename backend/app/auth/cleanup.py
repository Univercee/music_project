"""Forgetting registrations nobody finished, guests nobody uses, and the entries of
the journal of account management older than a year (auth/audit.py).

A registration is an address somebody typed. It becomes an account when the link
mailed to it is opened; if the link expires unopened, the row is removed (see
`AuthService.purge_expired_registrations`). This module is the clock: a task of
the process that asks for that every so often.

Every replica runs it. The removal is one statement and removing nothing is no
error, so they do not get in each other's way.
"""

from __future__ import annotations

import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.auth import audit
from app.auth.service import AuthService
from app.core.config import Settings
from app.core.mail import Mailer

logger = logging.getLogger(__name__)


async def purge_once(
    session_factory: async_sessionmaker[AsyncSession], settings: Settings, mailer: Mailer
) -> int:
    async with session_factory() as session:
        service = AuthService(session, settings, mailer)
        removed = await service.purge_expired_registrations()
        removed += await service.purge_idle_guests()
        return removed + await audit.forget_old(session)


async def purge_periodically(
    session_factory: async_sessionmaker[AsyncSession], settings: Settings, mailer: Mailer
) -> None:
    """Remove expired registrations and idle guests (auth/guests.py) now and then every
    `registration_cleanup_minutes`.

    Runs until cancelled. A failure (the database was away) is logged and the next
    round is tried as usual: nothing here is urgent.
    """
    pause = settings.registration_cleanup_minutes * 60
    while True:
        try:
            await purge_once(session_factory, settings, mailer)
        except Exception:
            logger.exception("expired registrations were not removed this time")
        await asyncio.sleep(pause)
