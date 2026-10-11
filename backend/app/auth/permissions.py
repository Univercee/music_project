"""The attributes an admin can be given.

An admin without any may only hand a user or a course over for moderation. What
an admin may decide beyond that is granted attribute by attribute, by root. Root
holds every attribute implicitly. To add one, name it here and check it with
`Subject.can` in the rule that needs it.
"""

from __future__ import annotations

# Decide a moderation case about a user: block the account or dismiss the case.
MODERATE_USERS = "moderation.users.decide"
# Decide a moderation case about a course or a lesson.
MODERATE_CONTENT = "moderation.content.decide"
# Edit the in-app documentation.
EDIT_HELP = "help.edit"

PERMISSIONS: tuple[str, ...] = (MODERATE_USERS, MODERATE_CONTENT, EDIT_HELP)
