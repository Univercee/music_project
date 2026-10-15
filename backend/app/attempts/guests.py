"""What a guest's attempts become when it signs in (see auth/guests.py).

Every attempt moves into the account: finished ones become its history, open ones
can be carried on. Of two open attempts at the same target only one may stay (one is
open per learner and target); the account's stays, being the one its other devices
know, and the guest's goes.
"""

from __future__ import annotations

import uuid

from sqlalchemy import delete, exists, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.attempts.models import IN_PROGRESS, Attempt


async def adopt_attempts(session: AsyncSession, guest_id: uuid.UUID, user_id: uuid.UUID) -> None:
    """Registered with `auth.hooks.on_guest_merged`. Does not commit."""
    mine = aliased(Attempt)
    open_in_account = exists().where(
        mine.user_id == user_id,
        mine.status == IN_PROGRESS,
        mine.kind == Attempt.kind,
        mine.target_id == Attempt.target_id,
    )
    await session.execute(
        delete(Attempt).where(
            Attempt.user_id == guest_id, Attempt.status == IN_PROGRESS, open_in_account
        )
    )
    await session.execute(
        update(Attempt).where(Attempt.user_id == guest_id).values(user_id=user_id)
    )
