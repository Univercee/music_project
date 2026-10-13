"""Set the role of an account, from the server.

    python -m scripts.roles set anna@example.com teacher

An account has one role: `student`, `teacher`, `admin` or `developer`. Setting it replaces the
one the account had; an admin who gets another role loses the admin permissions.
The root role is not set here: there is one root, created from the environment
(see scripts/root.py).
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from app.auth.service import ASSIGNABLE_ROLES, AuthService
from app.core.config import Settings, get_settings
from app.core.db import Database
from app.core.errors import NotFoundError
from app.core.mail import LogMailer


async def set_role(settings: Settings, email: str, role: str) -> str:
    """Give the account this role; returns a line describing the result."""
    database = Database(settings)
    try:
        async with database.session_factory() as session:
            service = AuthService(session, settings, LogMailer())
            user = await service.set_role_by_email(email, role)
            return f"{user.email} is now: {user.role}"
    finally:
        await database.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("action", choices=["set"])
    parser.add_argument("email")
    parser.add_argument("role", choices=list(ASSIGNABLE_ROLES))
    args = parser.parse_args()
    try:
        print(asyncio.run(set_role(get_settings(), args.email, args.role)))
    except (NotFoundError, ValueError) as exc:
        print(f"ERROR {getattr(exc, 'message', exc)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
