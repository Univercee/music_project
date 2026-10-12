"""What else happens when an account is given another role.

A role is a job of its own: a teacher has students, a student has teachers, and
neither has both. What an account held because of the role it had (its students,
its teachers, what was shared because of them) belongs to modules that sit above
this one. They register a hook here instead of being called by name, which keeps
the dependency pointing downwards. A hook runs inside the transaction that changes
the role, before it is committed: the role and what follows from it change
together, or not at all.
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

# (session, account, the role it had, the role it has now)
RoleHook = Callable[[AsyncSession, uuid.UUID, str, str], Awaitable[None]]

_role_hooks: list[RoleHook] = []


def on_role_changed(hook: RoleHook) -> RoleHook:
    """Register a hook; registering the same one twice has no effect."""
    if hook not in _role_hooks:
        _role_hooks.append(hook)
    return hook


def role_hooks() -> tuple[RoleHook, ...]:
    return tuple(_role_hooks)
