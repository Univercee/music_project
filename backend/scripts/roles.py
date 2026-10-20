"""Manage an account from the server, when the application cannot be used for it.

    python -m scripts.roles set anna@example.com teacher
    python -m scripts.roles grant boris@example.com accounts.manage
    python -m scripts.roles reset-second-factor boris@example.com

`set` gives an account one of the roles `student`, `teacher`, `admin` or `developer`,
in place of the one it had; permissions not made for the new role go. `grant` gives a
permission made for the account's role (auth/permissions.py), the first manager of the
accounts included. `reset-second-factor` removes the second factor of an account whose
phone and recovery codes are lost: every session ends, and the factor is set up anew
at the next sign-in.

Each change is written to the journal of account management (auth/audit.py), with
nobody as the one who did it: it was done from the server. The root role is not set
here: there is one root, created from the environment (see scripts/root.py).
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from app.auth import audit
from app.auth.permissions import PERMISSIONS
from app.auth.service import ASSIGNABLE_ROLES, AuthService
from app.core.config import Settings, get_settings
from app.core.db import Database
from app.core.errors import AppError
from app.core.mail import LogMailer, build_mailer


async def set_role(settings: Settings, email: str, role: str) -> str:
    """Give the account this role; returns a line describing the result."""
    database = Database(settings)
    try:
        async with database.session_factory() as session:
            service = AuthService(session, settings, LogMailer())
            user = await service.require_by_email(email)
            previous = user.role
            user = await service.set_role_by_email(email, role)
            if previous != role:
                audit.record(
                    session,
                    audit.ROLE_CHANGED,
                    target=user,
                    details={"before": previous, "after": role},
                )
                await session.commit()
            return f"{user.email} is now: {user.role}"
    finally:
        await database.dispose()


async def grant(settings: Settings, email: str, permission: str) -> str:
    database = Database(settings)
    try:
        async with database.session_factory() as session:
            service = AuthService(session, settings, LogMailer())
            user = await service.require_by_email(email)
            if user.role in ("root", "guest"):
                raise ValueError(f"an account of the role {user.role} is given nothing here")
            held = set(user.permission_set)
            given, _ = service.set_permissions_of(user, held | {permission}, user.id)
            if given:
                audit.record(
                    session,
                    audit.PERMISSIONS_CHANGED,
                    target=user,
                    details={"given": sorted(given), "taken": []},
                )
            await session.commit()
            return f"{user.email} may: {', '.join(user.permissions) or 'nothing beyond its role'}"
    finally:
        await database.dispose()


async def reset_second_factor(settings: Settings, email: str) -> str:
    database = Database(settings)
    try:
        async with database.session_factory() as session:
            service = AuthService(session, settings, build_mailer(settings))
            user = await service.require_by_email(email)
            service.reset_second_factor(user)
            await service.sessions.delete_all(user.id)
            audit.record(session, audit.SECOND_FACTOR_RESET, target=user)
            await session.commit()
            await service.tell_owner(user, "second_factor_reset")
            return f"{user.email} has no second factor now and is signed out everywhere"
    finally:
        await database.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    actions = parser.add_subparsers(dest="action", required=True)
    setting = actions.add_parser("set", help="give the account a role")
    setting.add_argument("email")
    setting.add_argument("role", choices=list(ASSIGNABLE_ROLES))
    granting = actions.add_parser("grant", help="give the account a permission")
    granting.add_argument("email")
    granting.add_argument("permission", choices=list(PERMISSIONS))
    resetting = actions.add_parser("reset-second-factor", help="remove the second factor")
    resetting.add_argument("email")
    args = parser.parse_args()
    settings = get_settings()
    try:
        if args.action == "set":
            line = asyncio.run(set_role(settings, args.email, args.role))
        elif args.action == "grant":
            line = asyncio.run(grant(settings, args.email, args.permission))
        else:
            line = asyncio.run(reset_second_factor(settings, args.email))
    except (AppError, ValueError) as exc:
        print(f"ERROR {getattr(exc, 'message', exc)}", file=sys.stderr)
        return 1
    print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
