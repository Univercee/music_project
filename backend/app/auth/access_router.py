"""The view root has of the accounts: who holds which role, what each admin may decide."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.auth import policy
from app.auth.deps import AuthServiceDep, CurrentUser, SubjectDep
from app.auth.models import User
from app.auth.schemas import AccountOut, AccountPageOut, PermissionsIn, Role, RolesIn
from app.core.authz import Subject, authorize


def _require_manager(subject: SubjectDep) -> Subject:
    authorize(
        subject,
        "manage",
        policy.ACCOUNT,
        code="root_required",
        message="only the root account manages roles and permissions",
    )
    return subject


router = APIRouter(prefix="/access", tags=["access"], dependencies=[Depends(_require_manager)])


def _account(user: User) -> AccountOut:
    return AccountOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        roles=user.roles,
        permissions=user.permissions,
        created_at=user.created_at,
        email_verified=user.email_verified_at is not None,
        disabled=user.disabled_at is not None,
        blocked=user.blocked_at is not None,
    )


@router.get("/users", response_model=AccountPageOut)
async def list_accounts(
    service: AuthServiceDep,
    q: Annotated[str | None, Query(max_length=100, description="Part of a name or e-mail")] = None,
    role: Annotated[Role | None, Query()] = None,
    cursor: Annotated[str | None, Query(max_length=320)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> AccountPageOut:
    users, next_cursor = await service.list_accounts(query=q, role=role, cursor=cursor, limit=limit)
    return AccountPageOut(items=[_account(user) for user in users], next_cursor=next_cursor)


@router.put("/users/{user_id}/roles", response_model=AccountOut)
async def set_account_roles(
    user_id: uuid.UUID, data: RolesIn, service: AuthServiceDep
) -> AccountOut:
    """Replace the roles of an account. Taking `admin` away also takes its permissions."""
    return _account(await service.set_roles(user_id, data.roles))


@router.put("/users/{user_id}/permissions", response_model=AccountOut)
async def set_account_permissions(
    user_id: uuid.UUID, data: PermissionsIn, actor: CurrentUser, service: AuthServiceDep
) -> AccountOut:
    """Replace what an admin may decide. An admin without permissions can only
    hand users and courses over for moderation."""
    return _account(await service.set_permissions(user_id, data.permissions, actor.id))
