"""Auth endpoints.

The refresh token is an httpOnly cookie scoped to this router's path, so page
scripts can never read it. The endpoints that act on the cookie alone (refresh,
logout) accept only same-origin requests, which rules out CSRF.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from fastapi import APIRouter, Request, Response, status

from app.auth.deps import AuthServiceDep, CurrentUser, SettingsDep
from app.auth.models import User
from app.auth.schemas import (
    LoginIn,
    RegisteredOut,
    RegisterIn,
    ResendVerificationIn,
    SessionOut,
    UserOut,
    UserPatch,
    VerifyEmailIn,
)
from app.core.config import Settings
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security import create_access_token

REFRESH_COOKIE = "fml_refresh"
_COOKIE_PATH = "/api/v1/auth"

router = APIRouter(tags=["auth"])


def _set_refresh_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        max_age=settings.refresh_token_ttl_days * 86_400,
        path=_COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        REFRESH_COOKIE,
        path=_COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
    )


def _require_same_origin(request: Request, settings: Settings) -> None:
    origin = request.headers.get("origin")
    if origin is None:
        return  # not a browser cross-site request: browsers always send Origin on those
    if urlsplit(origin).netloc == request.headers.get("host") or origin in settings.allowed_origins:
        return
    raise ForbiddenError("cross-origin request rejected", code="bad_origin")


def _session(user: User, settings: Settings) -> SessionOut:
    return SessionOut(
        access_token=create_access_token(user.id, settings),
        expires_in=settings.access_token_ttl_minutes * 60,
        user=UserOut.model_validate(user),
    )


@router.post("/auth/register", response_model=RegisteredOut, status_code=status.HTTP_201_CREATED)
async def register(data: RegisterIn, service: AuthServiceDep) -> RegisteredOut:
    """Create an account. It can sign in once the link mailed to it has been opened."""
    user = await service.register(data)
    return RegisteredOut(email=user.email)


@router.post("/auth/verify-email", status_code=status.HTTP_204_NO_CONTENT)
async def verify_email(data: VerifyEmailIn, service: AuthServiceDep) -> None:
    """Confirm the address a link was mailed to. The account may then sign in."""
    await service.verify_email(data.token)


@router.post("/auth/resend-verification", status_code=status.HTTP_204_NO_CONTENT)
async def resend_verification(data: ResendVerificationIn, service: AuthServiceDep) -> None:
    """Mail the confirmation link again. The answer is the same whether or not the
    address belongs to an account waiting for confirmation."""
    await service.resend_verification(data.email)


@router.post("/auth/login", response_model=SessionOut)
async def login(
    data: LoginIn, response: Response, service: AuthServiceDep, settings: SettingsDep
) -> SessionOut:
    user = await service.authenticate(data.email, data.password)
    _set_refresh_cookie(response, await service.issue_refresh_token(user.id), settings)
    return _session(user, settings)


@router.post("/auth/refresh", response_model=SessionOut)
async def refresh(
    request: Request, response: Response, service: AuthServiceDep, settings: SettingsDep
) -> SessionOut:
    """Exchange the refresh cookie for a new access token; the cookie is rotated."""
    _require_same_origin(request, settings)
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise UnauthorizedError("no session", code="invalid_refresh_token")
    user, new_token = await service.rotate_refresh_token(token)
    _set_refresh_cookie(response, new_token, settings)
    return _session(user, settings)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request, response: Response, service: AuthServiceDep, settings: SettingsDep
) -> None:
    _require_same_origin(request, settings)
    token = request.cookies.get(REFRESH_COOKIE)
    if token:
        await service.revoke_refresh_token(token)
    _clear_refresh_cookie(response, settings)


@router.get("/users/me", response_model=UserOut)
async def get_me(user: CurrentUser) -> User:
    return user


@router.patch("/users/me", response_model=UserOut)
async def update_me(patch: UserPatch, user: CurrentUser, service: AuthServiceDep) -> User:
    return await service.update_user(user, patch)


@router.post("/users/me/teacher", response_model=UserOut)
async def become_teacher(user: CurrentUser, service: AuthServiceDep) -> User:
    """Become a teacher instead of a student: the choice registration offers, made later."""
    return await service.become_teacher(user)
