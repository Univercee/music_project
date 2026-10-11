"""Emergency control of the root account, for someone with access to the server.

    python -m scripts.root confirm   # close root until its e-mail is confirmed again
    python -m scripts.root disable   # switch root off and end every session of it
    python -m scripts.root enable    # switch root back on

`confirm` mails a new confirmation link to the address of the root account and
ends its sessions: use it when someone else may have got in. `disable` shuts the
account completely until `enable`; a request already on its way with an old
token is refused too, because the account is read on every request.
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from app.auth.service import AuthService
from app.core.config import Settings, get_settings
from app.core.db import Database
from app.core.mail import Mailer, build_mailer

ACTIONS = ("confirm", "disable", "enable")


class NoRoot(Exception):
    """The installation has no root account: it is created when the application starts."""


async def control_root(settings: Settings, action: str, mailer: Mailer | None = None) -> str:
    """Apply the action to the root account; returns a line describing the result."""
    database = Database(settings)
    try:
        async with database.session_factory() as session:
            service = AuthService(session, settings, mailer or build_mailer(settings))
            root = await service.root()
            if root is None:
                raise NoRoot
            if action == "confirm":
                await service.require_confirmation_again(root)
                return (
                    f"{root.email} is closed until its e-mail is confirmed; "
                    "a new link has been sent and every session is ended"
                )
            if action == "disable":
                await service.set_disabled(root, True)
                return f"{root.email} is switched off and every session is ended"
            if action == "enable":
                await service.set_disabled(root, False)
                return f"{root.email} is switched on"
            raise ValueError(f"unknown action: {action!r}")
    finally:
        await database.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("action", choices=ACTIONS)
    args = parser.parse_args()
    try:
        print(asyncio.run(control_root(get_settings(), args.action)))
    except NoRoot:
        print(
            "ERROR there is no root account; start the application with FML_ROOT_EMAIL "
            "and FML_ROOT_PASSWORD set",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
