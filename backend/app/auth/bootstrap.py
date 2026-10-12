"""The accounts an installation starts with.

Run at every start-up; does something only the first time. The root account is
created from the environment when the database has none, and is never created
again or overwritten afterwards: change it through the application, not by
editing the environment. The official account, which authors the official
course, is given its credentials the same way.
"""

from __future__ import annotations

import logging

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.auth import handles
from app.auth.models import OFFICIAL_USER_ID, UNUSABLE_PASSWORD, User
from app.auth.service import AuthService
from app.core.authz import ROLE_ROOT, ROLE_TEACHER
from app.core.config import Settings
from app.core.mail import Mailer
from app.core.security import hash_password_async

logger = logging.getLogger(__name__)

# Arbitrary constant identifying the advisory lock: replicas starting together
# must not both find the installation without a root.
_BOOTSTRAP_LOCK = 0x464D4C_03
# What the product was called before: an official account still named so is renamed.
FORMER_NAMES = frozenset({"FiftyMinutesLearn"})


class BootstrapError(RuntimeError):
    """The installation cannot start as configured."""


async def ensure_accounts(
    session_factory: async_sessionmaker[AsyncSession], settings: Settings, mailer: Mailer
) -> None:
    """Create the root and the official account if the installation lacks them."""
    # Each step commits, which releases the lock, so each takes it for itself.
    async with session_factory() as session:
        await session.execute(select(func.pg_advisory_xact_lock(_BOOTSTRAP_LOCK)))
        created = await _ensure_root(session, AuthService(session, settings, mailer), settings)
    if created:
        logger.warning(
            "root account %s created; it can sign in after confirming its e-mail",
            settings.root_email.lower(),
        )
    async with session_factory() as session:
        await session.execute(select(func.pg_advisory_xact_lock(_BOOTSTRAP_LOCK)))
        await _ensure_official(session, AuthService(session, settings, mailer), settings)


async def _ensure_root(session: AsyncSession, service: AuthService, settings: Settings) -> bool:
    if await service.root() is not None:
        return False
    if not settings.root_email or not settings.root_password:
        raise BootstrapError(
            "this installation has no root account yet: set FML_ROOT_EMAIL and "
            "FML_ROOT_PASSWORD so that one can be created"
        )
    user = await service.find_by_email(settings.root_email)
    registered = user is not None
    if user is None:
        user = User(
            email=settings.root_email.lower(),
            display_name="Root",
            handle=await handles.suggest(session, "Root"),
            password_hash="",
            email_verified_at=None,
        )
        session.add(user)
    else:
        # Someone already uses this address: that account becomes the root.
        await service.delete_sessions(user.id)
        if user.handle is None:
            # It was a registration nobody had finished: it gets its password here,
            # not behind a link, so its handle is given here too.
            user.handle = await handles.suggest(session, user.display_name)
    user.password_hash = await hash_password_async(settings.root_password)
    user.email_verified_at = None
    if registered:
        # Whatever it was before (a teacher with students, say), it is not that any more.
        await service.change_role(user, ROLE_ROOT)
    else:
        service.assign_role(user, ROLE_ROOT)
    await session.flush()
    await service.send_verification(user)
    return True


async def _ensure_official(session: AsyncSession, service: AuthService, settings: Settings) -> None:
    user = await session.get(User, OFFICIAL_USER_ID)
    # The official account carries the name of the product: it follows a change of that
    # name for as long as nobody has given it a name of their own.
    if user is not None and user.display_name in FORMER_NAMES - {settings.app_name}:
        user.display_name = settings.app_name
        await session.commit()
    if user is not None and user.password_hash != UNUSABLE_PASSWORD:
        return
    if not settings.official_email or not settings.official_password:
        if user is None:
            # The course needs an owner even while nobody can sign in as it.
            session.add(await _placeholder(session, settings.app_name))
            await session.commit()
        logger.warning(
            "the official account has no credentials (FML_OFFICIAL_EMAIL, "
            "FML_OFFICIAL_PASSWORD): nobody can edit the official course"
        )
        return
    email = settings.official_email.lower()
    taken = await service.find_by_email(email)
    if taken is not None and taken.id != OFFICIAL_USER_ID:
        raise BootstrapError(
            f"FML_OFFICIAL_EMAIL ({email}) already belongs to another account; "
            "the official account needs an address of its own"
        )
    if user is None:
        user = await _placeholder(session, settings.app_name)
        session.add(user)
    user.email = email
    user.password_hash = await hash_password_async(settings.official_password)
    user.email_verified_at = None
    service.assign_role(user, ROLE_TEACHER)
    await session.flush()
    await service.send_verification(user)


async def _placeholder(session: AsyncSession, name: str) -> User:
    return User(
        id=OFFICIAL_USER_ID,
        email="official@system.invalid",
        display_name=name,
        # Named after the product as it is called now; a later change of that name
        # changes what the account is called, and not its addresses.
        handle=await handles.suggest(session, name),
        password_hash=UNUSABLE_PASSWORD,
        email_verified_at=None,
    )
