"""Wrong passwords slow the next attempts at that account, wherever they come from.

The gateway limits requests per address; somebody with many addresses is limited
here, per account. The first few wrong passwords cost nothing (people mistype); after
that each one makes the account wait longer before a password is checked again, up
to an hour. The right password, once it may be checked, sets the count back to
nothing. Waiting is not being locked out: the owner gets in when the wait is over,
and can always choose a new password by mail.
"""

from __future__ import annotations

from datetime import timedelta

from app.auth.models import User
from app.core.db import utcnow
from app.core.errors import TooManyRequestsError

FREE_ATTEMPTS = 5
MAX_WAIT = timedelta(hours=1)


def wait_for(failures: int) -> timedelta:
    """How long the account waits after this many wrong passwords in a row."""
    if failures < FREE_ATTEMPTS:
        return timedelta(0)
    return min(timedelta(minutes=2 ** (failures - FREE_ATTEMPTS)), MAX_WAIT)


def require_not_waiting(user: User) -> None:
    """Refuse to check a password while the account waits."""
    if user.locked_until is None:
        return
    left = (user.locked_until - utcnow()).total_seconds()
    if left > 0:
        raise TooManyRequestsError(
            "too many wrong passwords: try again later",
            code="too_many_attempts",
            details={"retry_after_seconds": int(left) + 1},
        )


def failed(user: User) -> None:
    """Count a wrong password. Does not commit."""
    user.failed_logins += 1
    wait = wait_for(user.failed_logins)
    user.locked_until = utcnow() + wait if wait else None


def succeeded(user: User) -> None:
    """The right password: nothing to wait for any more. Does not commit."""
    user.failed_logins = 0
    user.locked_until = None
