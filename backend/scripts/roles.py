"""Give a role to an account, or take one away.

    python -m scripts.roles grant anna@example.com teacher
    python -m scripts.roles revoke anna@example.com admin

For someone with access to the server. In the application the same is done by the
root account, which also decides what each admin may do. The root role itself is
neither given nor taken here: there is one root, created at first start.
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


async def change_role(settings: Settings, action: str, email: str, role: str) -> str:
    """Grant or revoke the role; returns a line describing the result."""
    database = Database(settings)
    try:
        async with database.session_factory() as session:
            service = AuthService(session, settings, LogMailer())
            change = service.grant_role if action == "grant" else service.revoke_role
            user = await change(email, role)
            return f"{user.email} now has: {', '.join(user.roles)}"
    finally:
        await database.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("action", choices=["grant", "revoke"])
    parser.add_argument("email")
    parser.add_argument("role", choices=list(ASSIGNABLE_ROLES))
    args = parser.parse_args()
    try:
        print(asyncio.run(change_role(get_settings(), args.action, args.email, args.role)))
    except (NotFoundError, ValueError) as exc:
        print(f"ERROR {getattr(exc, 'message', exc)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
