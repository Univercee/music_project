"""Account and session use cases."""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import exists, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import ROLE_ADMIN, ROLE_USER, RefreshToken, User
from app.auth.schemas import RegisterIn, UserPatch
from app.core.config import Settings
from app.core.db import utcnow
from app.core.errors import ConflictError, NotFoundError, UnauthorizedError
from app.core.security import (
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)

# Verified when the e-mail is unknown, so that response time does not reveal which
# addresses are registered.
_DUMMY_HASH = hash_password("timing-equaliser")
_MAX_SETTINGS_BYTES = 8_192
_REUSE_GRACE = timedelta(seconds=20)
# Arbitrary constant identifying the advisory lock taken while registering.
_REGISTRATION_LOCK = 0x464D4C_01


class AuthService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings

    async def register(self, data: RegisterIn) -> User:
        """Create an account. Whoever registers first, on an empty system, becomes its admin."""
        user = User(
            email=data.email.lower(),
            password_hash=hash_password(data.password),  # slow on purpose: done before the lock
            display_name=data.display_name.strip(),
            locale=data.locale,
        )
        # Registrations are serialised for the length of this transaction, so two people
        # signing up at the same moment cannot both find the system empty.
        await self._session.execute(select(func.pg_advisory_xact_lock(_REGISTRATION_LOCK)))
        user.role = ROLE_USER if await self.has_accounts() else ROLE_ADMIN
        self._session.add(user)
        try:
            await self._session.commit()
        except IntegrityError:
            await self._session.rollback()
            raise ConflictError("this e-mail is already registered", code="email_taken") from None
        return user

    async def has_accounts(self) -> bool:
        """Whether anyone has registered yet. The first one to do so becomes the admin."""
        return bool(await self._session.scalar(select(exists().where(User.id.is_not(None)))))

    async def authenticate(self, email: str, password: str) -> User:
        user = await self._session.scalar(select(User).where(User.email == email.lower()))
        if user is None:
            verify_password(password, _DUMMY_HASH)
            raise UnauthorizedError("wrong e-mail or password", code="invalid_credentials")
        if not verify_password(password, user.password_hash):
            raise UnauthorizedError("wrong e-mail or password", code="invalid_credentials")
        return user

    async def get_user(self, user_id: uuid.UUID) -> User:
        user = await self._session.get(User, user_id)
        if user is None:
            raise UnauthorizedError("account no longer exists", code="invalid_token")
        return user

    async def set_role(self, email: str, role: str) -> User:
        """Grant or withdraw a role. Deliberately not exposed over HTTP: see scripts/set_role.py."""
        if role not in (ROLE_USER, ROLE_ADMIN):
            raise ValueError(f"unknown role: {role!r}")
        user = await self._session.scalar(select(User).where(User.email == email.lower()))
        if user is None:
            raise NotFoundError(f"no account with e-mail {email!r}", code="user_not_found")
        user.role = role
        await self._session.commit()
        return user

    async def update_user(self, user: User, patch: UserPatch) -> User:
        if patch.display_name is not None:
            user.display_name = patch.display_name.strip()
        if patch.locale is not None:
            user.locale = patch.locale
        if patch.settings is not None:
            if len(str(patch.settings)) > _MAX_SETTINGS_BYTES:
                raise ConflictError("settings are too large", code="settings_too_large")
            user.settings = patch.settings
        await self._session.commit()
        return user

    # ----------------------------------------------------------------- refresh tokens

    async def issue_refresh_token(self, user_id: uuid.UUID) -> str:
        token = new_refresh_token()
        self._session.add(
            RefreshToken(
                user_id=user_id,
                token_hash=hash_refresh_token(token),
                expires_at=utcnow() + timedelta(days=self._settings.refresh_token_ttl_days),
            )
        )
        await self._session.commit()
        return token

    async def rotate_refresh_token(self, token: str) -> tuple[User, str]:
        """Exchange a refresh token for a new one. Each token works exactly once.

        The update is atomic, so two replicas racing on the same token cannot both
        succeed. A token presented again long after it was used means it leaked or
        was replayed: every session of that user is revoked. Within the grace period
        it is just two browser tabs refreshing at once; the loser retries with the
        cookie the winner received.
        """
        token_hash = hash_refresh_token(token)
        now = utcnow()
        user_id = await self._session.scalar(
            update(RefreshToken)
            .where(
                RefreshToken.token_hash == token_hash,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > now,
            )
            .values(revoked_at=now)
            .returning(RefreshToken.user_id)
        )
        if user_id is None:
            used = await self._session.scalar(
                select(RefreshToken).where(
                    RefreshToken.token_hash == token_hash, RefreshToken.revoked_at.is_not(None)
                )
            )
            replayed = (
                used is not None
                and used.revoked_at is not None
                and now - used.revoked_at > _REUSE_GRACE
            )
            if used is not None and replayed:
                await self._revoke_all(used.user_id)
            await self._session.commit()
            raise UnauthorizedError("session expired, sign in again", code="invalid_refresh_token")
        user = await self.get_user(user_id)
        return user, await self.issue_refresh_token(user_id)

    async def revoke_refresh_token(self, token: str) -> None:
        await self._session.execute(
            update(RefreshToken)
            .where(
                RefreshToken.token_hash == hash_refresh_token(token),
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=utcnow())
        )
        await self._session.commit()

    async def _revoke_all(self, user_id: uuid.UUID) -> None:
        await self._session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )
