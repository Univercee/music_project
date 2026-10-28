"""The attributes an account can be given, on top of what its role does.

Each attribute is for the roles whose work it is part of: an admin may be given
moderation, a developer the database, either the accounts. An account of another
role cannot hold it, and loses it when its role changes. Root holds every attribute
implicitly. What an admin or a developer may do beyond the bare role is granted
attribute by attribute, by root, or by somebody who holds `accounts.manage` (except
that one itself, which only root gives).

To add one, name it here with its roles and check it with `Subject.can` in the rule
that needs it.
"""

from __future__ import annotations

from app.core.authz import ROLE_ADMIN, ROLE_DEVELOPER

# Decide a moderation case about a user: block the account or dismiss the case.
MODERATE_USERS = "moderation.users.decide"
# Decide a moderation case about a course or a lesson.
MODERATE_CONTENT = "moderation.content.decide"
# Edit the in-app documentation.
EDIT_HELP = "help.edit"
# Create, change, switch off and remove accounts, other than root and other managers.
MANAGE_ACCOUNTS = "accounts.manage"
# Count visits and say what search engines may index: the page "SEO" (app/seo).
MANAGE_SEO = "seo.manage"
# Open the database at dev. (Adminer); what it may do there is the Postgres account's.
USE_DATABASE = "tools.database"

# Which roles may hold each attribute, in the order they are shown.
APPLIES_TO: dict[str, tuple[str, ...]] = {
    MODERATE_USERS: (ROLE_ADMIN,),
    MODERATE_CONTENT: (ROLE_ADMIN,),
    EDIT_HELP: (ROLE_ADMIN,),
    MANAGE_SEO: (ROLE_ADMIN,),
    MANAGE_ACCOUNTS: (ROLE_ADMIN, ROLE_DEVELOPER),
    USE_DATABASE: (ROLE_DEVELOPER,),
}
PERMISSIONS: tuple[str, ...] = tuple(APPLIES_TO)
# Given and taken by root alone: whoever holds it could otherwise hand it on.
ROOT_GIVES: frozenset[str] = frozenset({MANAGE_ACCOUNTS})


def for_role(role: str) -> tuple[str, ...]:
    """The attributes an account of this role can hold."""
    return tuple(permission for permission, roles in APPLIES_TO.items() if role in roles)
