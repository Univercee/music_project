"""FastAPI dependencies for authentication and for the commonest access checks."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.auth.models import User
from app.auth.service import AuthService
from app.core.authz import ANONYMOUS, ROLE_GUEST, Subject
from app.core.config import Settings
from app.core.db import SessionDep
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.mail import Mailer
from app.core.notify import Notifier
from app.core.observability import note_user
from app.core.security import decode_access_token

_bearer = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


SettingsDep = Annotated[Settings, Depends(get_app_settings)]


def get_mailer(request: Request) -> Mailer:
    mailer: Mailer = request.app.state.mailer
    return mailer


MailerDep = Annotated[Mailer, Depends(get_mailer)]


def get_auth_service(session: SessionDep, settings: SettingsDep, mailer: MailerDep) -> AuthService:
    return AuthService(session, settings, mailer)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


def get_notifier(request: Request) -> Notifier:
    notifier: Notifier = request.app.state.notifier
    return notifier


NotifierDep = Annotated[Notifier, Depends(get_notifier)]


def client_address(request: Request) -> str | None:
    """Where the request came from. Behind the gateway uvicorn takes it from
    X-Forwarded-For (--proxy-headers), so this is the visitor, not the gateway."""
    return request.client.host if request.client else None


# What an account that must set up its second factor may still do: see who it is,
# set the factor up, change its password, and leave. Paths under /api/v1.
_UNTIL_SECOND_FACTOR = ("/users/me", "/auth/second-factor", "/auth/password", "/auth/logout")


async def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    service: AuthServiceDep,
    settings: SettingsDep,
) -> User:
    """The account is read from the database on every request, so a change of its
    roles, permissions or state takes effect at once, without a new sign-in."""
    if credentials is None:
        raise UnauthorizedError("authentication required", code="not_authenticated")
    user = await service.get_user(decode_access_token(credentials.credentials, settings))
    note_user(request, user.id, user.role)
    if service.needs_second_factor(user):
        route = getattr(request.scope.get("route"), "path", request.url.path)
        if not route.removeprefix("/api/v1").startswith(_UNTIL_SECOND_FACTOR):
            raise ForbiddenError(
                "set up the second factor first", code="second_factor_setup_required"
            )
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_account(user: CurrentUser) -> User:
    """The current user, if it is an account: a guest is refused.

    A guest (public lessons tried without an account, auth/guests.py) has a session
    like anybody, so `CurrentUser` lets it through. What is kept in an account (its
    history, what it sent, what is shared with it) depends on this instead. A route
    for a role or a permission needs neither: no guest holds one.
    """
    if user.role == ROLE_GUEST:
        raise ForbiddenError("this is kept in an account", code="account_required")
    return user


AccountUser = Annotated[User, Depends(get_account)]


async def get_maybe_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    service: AuthServiceDep,
    settings: SettingsDep,
) -> User | None:
    """The account, for what anybody may read: public courses and lessons, help.

    No session at all is somebody without an account (`None`, see `subject_of`). A
    session that is wrong or expired is still refused, as everywhere: the client then
    renews it and asks again, and is answered as the account it is.
    """
    if credentials is None:
        return None
    return await get_current_user(request, credentials, service, settings)


MaybeUser = Annotated[User | None, Depends(get_maybe_user)]


def subject_of(user: User | None) -> Subject:
    """Who a request acts as: the account, or anybody (`ANONYMOUS`)."""
    return user.subject if user is not None else ANONYMOUS


def get_viewer_id(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    settings: SettingsDep,
) -> uuid.UUID | None:
    """Whose request this is, if it says: the account id in a valid access token.

    It authenticates nobody (the account is not read, so it may be blocked or gone)
    and is only for looking things up on behalf of the asker, such as what was
    shared with them. Endpoints that need an account depend on `CurrentUser`.
    """
    if credentials is None:
        return None
    try:
        return decode_access_token(credentials.credentials, settings)
    except UnauthorizedError:
        return None


ViewerId = Annotated[uuid.UUID | None, Depends(get_viewer_id)]


def get_subject(user: CurrentUser) -> Subject:
    return user.subject


SubjectDep = Annotated[Subject, Depends(get_subject)]


def require_role(*roles: str) -> Callable[[User], Awaitable[User]]:
    """A dependency that lets only accounts of this role, or of one of these, through.
    The refusal is named after the first: `require_role(ROLE_ADMIN, ROLE_ROOT)` is
    `admin_required`."""

    async def check(user: CurrentUser) -> User:
        if user.role not in roles:
            raise ForbiddenError(
                f"the {' or '.join(roles)} role is required", code=f"{roles[0]}_required"
            )
        return user

    return check


def require_permission(permission: str) -> Callable[[User], Awaitable[User]]:
    """A dependency that lets only admins holding this attribute (and root) through."""

    async def check(user: CurrentUser) -> User:
        if not user.subject.can(permission):
            raise ForbiddenError(
                "this needs a permission you do not have",
                code="permission_required",
                details={"permission": permission},
            )
        return user

    return check
