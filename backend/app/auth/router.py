"""Auth endpoints.

The refresh token is an httpOnly cookie scoped to this router's path, so page
scripts can never read it. The endpoints that act on the cookie alone (refresh,
logout) accept only same-origin requests, which rules out CSRF.

When the parts of the installation have hosts of their own (`base_domain`), the
cookie is for all of them: one sign-in, at whichever host, is a session at every
one. Each host still asks its own `/api`, so "same origin" means what it meant.

The tools at dev. (Grafana and the rest) are not pages of the application and hold
no access token. Their way in is a cookie of that host alone, asked for by an
account that may have it and shown to the gateway with every request (`gate`).
"""

from __future__ import annotations

import re
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Query, Request, Response, status

from app.auth.deps import AuthServiceDep, CurrentUser, SettingsDep
from app.auth.handles import MAX_LENGTH, MIN_LENGTH
from app.auth.models import UNUSABLE_PASSWORD, User
from app.auth.schemas import (
    GuestIn,
    HandleOut,
    LoginIn,
    RegisteredOut,
    RegisterIn,
    ResendVerificationIn,
    SessionOut,
    SiteOut,
    UserOut,
    UserPatch,
    VerificationIn,
    VerificationOut,
    VerifiedOut,
    VerifyEmailIn,
)
from app.auth.service import require_active
from app.core.authz import ROLE_DEVELOPER, ROLE_ROOT
from app.core.config import Settings
from app.core.errors import AppError, ForbiddenError, UnauthorizedError
from app.core.schema import SLUG_PATTERN
from app.core.security import create_access_token, create_dev_token, decode_dev_token

REFRESH_COOKIE = "fml_refresh"
_COOKIE_PATH = "/api/v1/auth"
DEV_COOKIE = "fml_dev"
# Who may use the tools at dev.: those whose work it is, and root, who goes everywhere.
_TOOL_ROLES = (ROLE_DEVELOPER, ROLE_ROOT)

router = APIRouter(tags=["auth"])


def _set_refresh_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        max_age=settings.refresh_token_ttl_days * 86_400,
        path=_COOKIE_PATH,
        domain=settings.cookie_domain,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        REFRESH_COOKIE,
        path=_COOKIE_PATH,
        domain=settings.cookie_domain,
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
    """Ask for an account: a link is mailed, and the password is chosen after opening it.

    The answer is the same whether the address is new, waiting for its link to be
    opened, or already has an account (which is then left as it is).
    """
    await service.register(data)
    return RegisteredOut(email=data.email.lower())


@router.get("/auth/handle", response_model=HandleOut)
async def check_handle(
    service: AuthServiceDep,
    name: Annotated[
        str | None, Query(max_length=80, description="A display name: suggest a handle for it")
    ] = None,
    handle: Annotated[
        str | None, Query(max_length=64, description="A handle somebody typed: can it be had?")
    ] = None,
) -> HandleOut:
    """What the page that finishes a registration asks while it is filled in.

    With `handle`: whether an account choosing one now could take it. Otherwise a
    free handle made from `name`. Handles are public (every address of an author
    starts with one), so saying which are taken gives nothing away.
    """
    if handle is None:
        return HandleOut(handle=await service.suggest_handle(name or ""), available=True)
    handle = handle.strip().lower()
    if not (MIN_LENGTH <= len(handle) <= MAX_LENGTH and re.fullmatch(SLUG_PATTERN, handle)):
        return HandleOut(handle=handle, available=False, reason="invalid")
    available, reason = await service.handle_status(handle)
    return HandleOut(handle=handle, available=available, reason=reason)


@router.post("/auth/verification", response_model=VerificationOut)
async def verification(data: VerificationIn, service: AuthServiceDep) -> VerificationOut:
    """What a link from a confirmation mail is for. Does not use the link up."""
    user = await service.verification(data.token)
    waiting = user.password_hash == UNUSABLE_PASSWORD
    return VerificationOut(
        email=user.email,
        display_name=user.display_name,
        password_required=waiting,
        handle=await service.suggest_handle(user.display_name) if waiting else user.handle,
    )


@router.post("/auth/verify-email", response_model=VerifiedOut)
async def verify_email(
    data: VerifyEmailIn,
    request: Request,
    response: Response,
    service: AuthServiceDep,
    settings: SettingsDep,
) -> VerifiedOut:
    """Confirm the address a link was mailed to.

    An account without a password gets the one sent here, and its handle, and is
    signed in at once: the request proves the mailbox is theirs and carries what
    they chose. An account that has a password is only confirmed, and signs in as usual.
    """
    user, password_set = await service.verify_email(data.token, data.password, data.handle)
    if not password_set:
        return VerifiedOut(session=None)
    try:
        require_active(user)
    except AppError:
        # Switched off or blocked meanwhile: confirmed, and told why at sign-in.
        return VerifiedOut(session=None)
    await service.adopt_guest(request.cookies.get(REFRESH_COOKIE), user)
    _set_refresh_cookie(response, await service.sessions.issue(user.id), settings)
    return VerifiedOut(session=_session(user, settings))


@router.post("/auth/resend-verification", status_code=status.HTTP_204_NO_CONTENT)
async def resend_verification(data: ResendVerificationIn, service: AuthServiceDep) -> None:
    """Mail the confirmation link again. The answer is the same whether or not the
    address belongs to an account waiting for confirmation."""
    await service.resend_verification(data.email)


@router.post("/auth/login", response_model=SessionOut)
async def login(
    data: LoginIn,
    request: Request,
    response: Response,
    service: AuthServiceDep,
    settings: SettingsDep,
) -> SessionOut:
    """Sign in. What was done here as a guest (public lessons tried without an account)
    moves into the account."""
    user = await service.authenticate(data.email, data.password)
    await service.adopt_guest(request.cookies.get(REFRESH_COOKIE), user)
    _set_refresh_cookie(response, await service.sessions.issue(user.id), settings)
    return _session(user, settings)


@router.post("/auth/guest", response_model=SessionOut)
async def guest(
    data: GuestIn,
    request: Request,
    response: Response,
    service: AuthServiceDep,
    settings: SettingsDep,
) -> SessionOut:
    """A session for doing something in public lessons without an account: answering,
    taking a test, resuming where one left off.

    Asked for only when there is something to keep, not to read. A browser that has a
    session gets that one back, so this never signs anybody out. What the guest does
    moves into the account it later signs in to, or registers, in the same browser.
    """
    _require_same_origin(request, settings)
    user, token = await service.guest_session(request.cookies.get(REFRESH_COOKIE), data.locale)
    _set_refresh_cookie(response, token, settings)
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
    user, new_token = await service.refresh(token)
    _set_refresh_cookie(response, new_token, settings)
    return _session(user, settings)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request, response: Response, service: AuthServiceDep, settings: SettingsDep
) -> None:
    _require_same_origin(request, settings)
    token = request.cookies.get(REFRESH_COOKIE)
    if token:
        await service.sessions.revoke(token)
    _clear_refresh_cookie(response, settings)
    _clear_dev_cookie(response, settings)


def _clear_dev_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        DEV_COOKIE, path="/", httponly=True, secure=settings.cookie_secure, samesite="strict"
    )


@router.post("/auth/dev-session", status_code=status.HTTP_204_NO_CONTENT)
async def open_dev_session(user: CurrentUser, response: Response, settings: SettingsDep) -> None:
    """Let the asker into the tools at dev.: sets the cookie the gateway asks for.

    The cookie is for the host that asked and no other (it has no domain), so it is
    asked for from dev. itself. Developers and root only.
    """
    if user.role not in _TOOL_ROLES:
        raise ForbiddenError("the developer role is required", code="developer_required")
    response.set_cookie(
        DEV_COOKIE,
        create_dev_token(user.id, settings),
        max_age=settings.dev_session_hours * 3600,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
    )


@router.get("/auth/gate", status_code=status.HTTP_204_NO_CONTENT)
async def gate(
    request: Request, response: Response, service: AuthServiceDep, settings: SettingsDep
) -> None:
    """What the gateway asks before it passes a request on to a tool at dev.

    204 with the account's e-mail in `X-Auth-User` (Grafana signs that account in),
    401 otherwise. The account is read each time, so an account that stops being a
    developer, or is blocked, is out with its next request.
    """
    token = request.cookies.get(DEV_COOKIE)
    if not token:
        raise UnauthorizedError("no session for the tools", code="not_authenticated")
    user = await service.get_user(decode_dev_token(token, settings))
    if user.role not in _TOOL_ROLES:
        raise UnauthorizedError("no session for the tools", code="not_authenticated")
    response.headers["X-Auth-User"] = user.email
    response.headers["X-Auth-Role"] = user.role


@router.get("/site", response_model=SiteOut, tags=["site"])
async def site(settings: SettingsDep) -> SiteOut:
    """Where the parts of the installation are. The same for everybody, signed in or not."""
    return SiteOut(
        subdomains=bool(settings.base_domain),
        home=settings.public_url.rstrip("/"),
        app=settings.host_url("app"),
        admin=settings.host_url("admin"),
        dev=settings.host_url("dev"),
    )


@router.get("/users/me", response_model=UserOut)
async def get_me(user: CurrentUser) -> User:
    return user


@router.patch("/users/me", response_model=UserOut)
async def update_me(patch: UserPatch, user: CurrentUser, service: AuthServiceDep) -> User:
    return await service.update_user(user, patch)
