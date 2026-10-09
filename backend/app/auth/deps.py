"""FastAPI dependencies for authentication."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.auth.models import ROLE_ADMIN, User
from app.auth.service import AuthService
from app.core.config import Settings
from app.core.db import SessionDep
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token

_bearer = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


SettingsDep = Annotated[Settings, Depends(get_app_settings)]


def get_auth_service(session: SessionDep, settings: SettingsDep) -> AuthService:
    return AuthService(session, settings)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    service: AuthServiceDep,
    settings: SettingsDep,
) -> User:
    if credentials is None:
        raise UnauthorizedError("authentication required", code="not_authenticated")
    return await service.get_user(decode_access_token(credentials.credentials, settings))


CurrentUser = Annotated[User, Depends(get_current_user)]


def is_admin(user: User) -> bool:
    return user.role == ROLE_ADMIN


async def require_admin(user: CurrentUser) -> User:
    """The role is read from the database on every request: withdrawing it takes effect at once."""
    if not is_admin(user):
        raise ForbiddenError("administrator rights are required", code="admin_required")
    return user


AdminUser = Annotated[User, Depends(require_admin)]
