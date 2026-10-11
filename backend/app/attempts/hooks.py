"""What else happens when an attempt is finished.

Finishing an attempt can concern modules that sit above this one (results are
passed on to a teacher, for one). They register a hook here instead of being
called by name, which keeps the dependency pointing downwards. A hook runs
inside the transaction that closes the attempt, before it is committed: what it
writes is saved together with the result, or not at all.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.attempts.models import Attempt

FinishHook = Callable[[AsyncSession, Attempt], Awaitable[None]]

_finish_hooks: list[FinishHook] = []


def on_finished(hook: FinishHook) -> FinishHook:
    """Register a hook; registering the same one twice has no effect."""
    if hook not in _finish_hooks:
        _finish_hooks.append(hook)
    return hook


def finish_hooks() -> tuple[FinishHook, ...]:
    return tuple(_finish_hooks)
