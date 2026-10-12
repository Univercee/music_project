"""The list of what follows a change of role: see app/auth/hooks.py."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import hooks


async def test_a_hook_is_registered_once_and_listed_in_order(monkeypatch: object) -> None:
    assert hasattr(monkeypatch, "setattr")
    monkeypatch.setattr(hooks, "_role_hooks", [])  # type: ignore[attr-defined]

    async def first(session: AsyncSession, user_id: uuid.UUID, previous: str, role: str) -> None:
        return None

    async def second(session: AsyncSession, user_id: uuid.UUID, previous: str, role: str) -> None:
        return None

    assert hooks.on_role_changed(first) is first
    hooks.on_role_changed(second)
    hooks.on_role_changed(first)
    assert hooks.role_hooks() == (first, second)
