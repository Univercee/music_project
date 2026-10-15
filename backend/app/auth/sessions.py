"""Sessions: the refresh tokens that keep an account signed in.

A session is one refresh token, stored as its hash. It works once: using it
gives the next one. `AuthService` holds one of these and says when a session
starts and ends; what a token is and how one is spent is here.
"""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import RefreshToken
from app.core.config import Settings
from app.core.db import utcnow
from app.core.errors import UnauthorizedError
from app.core.security import hash_refresh_token, new_refresh_token

# Two tabs of one browser may refresh at the same moment: the one that comes second
# is not an attack.
_REUSE_GRACE = timedelta(seconds=20)


class Sessions:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings

    async def issue(self, user_id: uuid.UUID) -> str:
        """Start a session of the account; returns its token, which is not stored."""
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

    async def spend(self, token: str) -> uuid.UUID:
        """Use a token up; returns whose it was. Each token works exactly once.

        The update is atomic, so two replicas racing on the same token cannot both
        succeed. A token presented again long after it was used means it leaked or
        was replayed: every session of that user is revoked. Within the grace period
        it is just two browser tabs refreshing at once; the loser retries with the
        cookie the winner received.
        """
        token_hash = hash_refresh_token(token)
        now = utcnow()
        user_id: uuid.UUID | None = await self._session.scalar(
            update(RefreshToken)
            .where(
                RefreshToken.token_hash == token_hash,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > now,
            )
            .values(revoked_at=now)
            .returning(RefreshToken.user_id)
        )
        if user_id is not None:
            return user_id
        used = await self._session.scalar(
            select(RefreshToken).where(
                RefreshToken.token_hash == token_hash, RefreshToken.revoked_at.is_not(None)
            )
        )
        if (
            used is not None
            and used.revoked_at is not None
            and now - used.revoked_at > _REUSE_GRACE
        ):
            await self._revoke_all(used.user_id)
        await self._session.commit()
        raise UnauthorizedError("session expired, sign in again", code="invalid_refresh_token")

    async def revoke(self, token: str) -> None:
        """End the session this token belongs to: signing out."""
        await self._session.execute(
            update(RefreshToken)
            .where(
                RefreshToken.token_hash == hash_refresh_token(token),
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=utcnow())
        )
        await self._session.commit()

    async def owner(self, token: str) -> uuid.UUID | None:
        """Whose live session this token is, without using it up. None: nobody's."""
        user_id: uuid.UUID | None = await self._session.scalar(
            select(RefreshToken.user_id).where(
                RefreshToken.token_hash == hash_refresh_token(token),
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > utcnow(),
            )
        )
        return user_id

    async def delete_all(self, user_id: uuid.UUID) -> None:
        """End every session of the account: no refresh token of it survives. Does not commit."""
        await self._session.execute(delete(RefreshToken).where(RefreshToken.user_id == user_id))

    async def _revoke_all(self, user_id: uuid.UUID) -> None:
        await self._session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )
