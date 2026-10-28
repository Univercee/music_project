"""The name an account has in addresses: `/{handle}/{course}/{lesson}`.

It is chosen when the link mailed to a new account is opened, together with the
password: a free one is made from the display name, and whoever opened the link
may write another in its place, if nobody has it. Not earlier: an address
somebody merely typed into the registration form holds no name, and nobody but the
owner of the mailbox names the account. After that it never changes: every address
of everything the account publishes starts with it, and so does the identity of
that content in the database.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import StringConstraints
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.core.schema import SLUG_PATTERN
from app.core.slugs import slugify, unique_slug

MIN_LENGTH = 3
MAX_LENGTH = 32

Handle = Annotated[
    str, StringConstraints(pattern=SLUG_PATTERN, min_length=MIN_LENGTH, max_length=MAX_LENGTH)
]

# An address starts with the handle, so a handle must not be the first word of any
# other address of the application: its pages, its API, what the gateway serves.
# The pages are checked against the frontend's router by tests/test_addresses.py.
RESERVED = frozenset(
    {
        # pages
        "access", "feedback", "glossary", "help", "history", "join", "login", "moderation",
        "portal", "register", "seo", "settings", "studio", "teaching", "verify-email",
        "forgot-password", "reset-password",
        # served beside them; the static site is under a language ("/en/"), which is
        # shorter than a handle can be, and goes into the application through /learn
        "api", "assets", "locales", "static", "fonts", "learn",
        # too easily mistaken for the installation speaking
        "admin", "administrator", "support", "system", "official", "moderator",
        # words addresses may need later
        "about", "account", "accounts", "auth", "catalog", "content", "course", "courses",
        "docs", "hub", "lesson", "lessons", "me", "new", "search", "topic", "topics",
        "user", "users",
    }
)  # fmt: skip

_FALLBACK = "user"


def problem_with(handle: str) -> str | None:
    """Why a handle cannot be used whoever asks, or None. Says nothing of whether it is free."""
    if handle in RESERVED:
        return "reserved"
    return None


def handle_base(name: str) -> str:
    """What a handle made from this name starts as, before it is made unique."""
    base = slugify(name, fallback=_FALLBACK, max_length=MAX_LENGTH - 4)
    if len(base) < MIN_LENGTH:
        base = f"{base}-{_FALLBACK}"
    return base


async def is_free(session: AsyncSession, handle: str) -> bool:
    return await session.scalar(select(User.id).where(User.handle == handle)) is None


async def suggest(session: AsyncSession, name: str) -> str:
    """A free handle for this name: its slug, numbered if others have it."""
    base = handle_base(name)
    like = base.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    rows = await session.scalars(
        select(User.handle).where(User.handle.like(f"{like}%", escape="\\"))
    )
    taken = {handle for handle in rows if handle is not None}
    return unique_slug(base, taken | RESERVED, max_length=MAX_LENGTH)
