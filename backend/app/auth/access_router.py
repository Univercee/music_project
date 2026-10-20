"""Managing the accounts: root, and whoever holds `accounts.manage` (auth/management.py).

Reading the list and the journal needs only the right to manage. Every change also
needs the one asking to have typed their password again, and the code of their
second factor if they have one: a session that somebody stole does not change accounts
by itself. Either in the headers `X-Confirm-Password` and `X-Confirm-Code` of the
change, or once, to POST /auth/confirm, whose token in `X-Confirm-Token` stands for
them for a few minutes (a code of the authenticator is good once, and several changes
in a row should not need several).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status

from app.auth import audit, policy
from app.auth.deps import (
    AuthServiceDep,
    CurrentUser,
    NotifierDep,
    SettingsDep,
    SubjectDep,
    client_address,
)
from app.auth.management import AccountManager
from app.auth.models import User
from app.auth.schemas import (
    AccountIn,
    AccountOut,
    AccountPageOut,
    AuditEventOut,
    AuditPageOut,
    PermissionsIn,
    Role,
    RoleIn,
)
from app.core.authz import Subject, authorize
from app.core.db import SessionDep
from app.core.security import confirmed_by


def _require_manager(subject: SubjectDep) -> Subject:
    authorize(
        subject,
        "manage",
        policy.ACCOUNT,
        code="root_required",
        message="only root, and those it lets, manage the accounts",
    )
    return subject


router = APIRouter(prefix="/access", tags=["access"], dependencies=[Depends(_require_manager)])


async def _manager(
    request: Request,
    session: SessionDep,
    actor: CurrentUser,
    service: AuthServiceDep,
    notifier: NotifierDep,
    settings: SettingsDep,
    password: Annotated[
        str | None,
        Header(alias="X-Confirm-Password", description="The password of the one asking"),
    ] = None,
    code: Annotated[
        str | None,
        Header(alias="X-Confirm-Code", description="Their second factor's code, if they have one"),
    ] = None,
    confirmed: Annotated[
        str | None,
        Header(alias="X-Confirm-Token", description="From POST /auth/confirm, a moment ago"),
    ] = None,
) -> AccountManager:
    """The manager of the accounts, as the one asking, once they confirmed it is them."""
    manager = AccountManager(session, service, notifier, actor, client_address(request))
    if confirmed is None or confirmed_by(confirmed, settings) != actor.id:
        await manager.confirm(password, code)
    return manager


Manager = Annotated[AccountManager, Depends(_manager)]


def _account(user: User) -> AccountOut:
    return AccountOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        handle=user.handle,
        role=user.role,
        permissions=user.permissions,
        created_at=user.created_at,
        email_verified=user.email_verified_at is not None,
        disabled=user.disabled_at is not None,
        blocked=user.blocked_at is not None,
        second_factor=user.second_factor,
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


@router.post("/users", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
async def create_account(data: AccountIn, manager: Manager) -> AccountOut:
    """A new account of this role. Its owner gets the link of a registration and chooses
    the password and the handle; until then nobody can sign in as it."""
    return _account(await manager.create(data.email, data.display_name, data.role, data.locale))


@router.put("/users/{user_id}/role", response_model=AccountOut)
async def set_account_role(user_id: uuid.UUID, data: RoleIn, manager: Manager) -> AccountOut:
    """Give the account another role. What it held because of the one it had goes with
    it: the permissions not made for the new role, a teacher's students."""
    return _account(await manager.set_role(user_id, data.role))


@router.put("/users/{user_id}/permissions", response_model=AccountOut)
async def set_account_permissions(
    user_id: uuid.UUID, data: PermissionsIn, manager: Manager
) -> AccountOut:
    """Replace what the account may do beyond its role. Each permission must be made for
    its role; `accounts.manage` is given by root alone."""
    return _account(await manager.set_permissions(user_id, list(data.permissions)))


@router.post("/users/{user_id}/disable", response_model=AccountOut)
async def disable_account(user_id: uuid.UUID, manager: Manager) -> AccountOut:
    """Switch the account off: every session ends, and nobody signs in as it until it
    is switched on again. What it owns stays."""
    return _account(await manager.set_disabled(user_id, True))


@router.post("/users/{user_id}/enable", response_model=AccountOut)
async def enable_account(user_id: uuid.UUID, manager: Manager) -> AccountOut:
    return _account(await manager.set_disabled(user_id, False))


@router.post("/users/{user_id}/password-reset", response_model=AccountOut)
async def force_new_password(user_id: uuid.UUID, manager: Manager) -> AccountOut:
    """The password stops working and every session ends; the owner is mailed a link to
    choose another. Nobody but the owner ever knows it."""
    return _account(await manager.force_new_password(user_id))


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(user_id: uuid.UUID, manager: Manager) -> Response:
    """Remove the account of an admin or a developer. Others are switched off instead:
    their courses and history are not thrown away with a click."""
    await manager.delete(user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/audit", response_model=AuditPageOut)
async def journal(
    session: SessionDep,
    before: Annotated[datetime | None, Query(description="From an earlier page")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> AuditPageOut:
    """What was done to accounts, newest first. Nothing in it can be changed."""
    events, next_before = await audit.page(session, before=before, limit=limit)
    return AuditPageOut(
        items=[AuditEventOut.model_validate(event) for event in events], next_before=next_before
    )
