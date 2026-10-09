"""Grant or withdraw the admin role.

    python -m scripts.set_role teacher@example.com admin
    python -m scripts.set_role teacher@example.com user

The first account of an installation becomes an admin by itself. Further admins
are made here, by someone with access to the server; there is no API for it.
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from app.auth.models import ROLE_ADMIN, ROLE_USER
from app.auth.service import AuthService
from app.core.config import Settings, get_settings
from app.core.db import Database
from app.core.errors import NotFoundError


async def set_role(settings: Settings, email: str, role: str) -> str:
    """Change the role of the account with this e-mail; returns a line describing the result."""
    database = Database(settings)
    try:
        async with database.session_factory() as session:
            user = await AuthService(session, settings).set_role(email, role)
            return f"{user.email} is now {user.role}"
    finally:
        await database.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("email")
    parser.add_argument("role", choices=[ROLE_ADMIN, ROLE_USER])
    args = parser.parse_args()
    try:
        print(asyncio.run(set_role(get_settings(), args.email, args.role)))
    except NotFoundError as exc:
        print(f"ERROR {exc.message}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
