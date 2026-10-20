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

from app.auth.deps import AccountUser, AuthServiceDep, CurrentUser, SettingsDep, client_address
from app.auth.handles import MAX_LENGTH, MIN_LENGTH
from app.auth.models import PURPOSE_RESET, UNUSABLE_PASSWORD, User
from app.auth.permissions import USE_DATABASE
from app.auth.schemas import (
    ConfirmedOut,
    ConfirmIn,
    GuestIn,
    HandleOut,
    LoginIn,
    PasswordChangeIn,
    PasswordResetConfirmIn,
    PasswordResetIn,
    RecoveryCodesOut,
    RegisteredOut,
    RegisterIn,
    ResendVerificationIn,
    SecondFactorCodeIn,
    SecondFactorSetupOut,
    SessionOut,
    SiteOut,
    UserOut,
    UserPatch,
    VerificationIn,
    VerificationOut,
    VerifiedOut,
    VerifyEmailIn,
)
from app.auth.service import needs_second_factor, require_active
from app.core.authz import ROLE_DEVELOPER, ROLE_ROOT
from app.core.config import Settings
from app.core.errors import AppError, ForbiddenError, UnauthorizedError
from app.core.schema import SLUG_PATTERN
from app.core.security import (
    CONFIRMED_MINUTES,
    create_access_token,
    create_confirmed_token,
    create_dev_token,
    decode_dev_token,
)

REFRESH_COOKIE = "easymusic_refresh"
_COOKIE_PATH = "/api/v1/auth"
DEV_COOKIE = "easymusic_dev"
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


def _user_out(user: User, settings: Settings) -> UserOut:
    out = UserOut.model_validate(user)
    out.second_factor_required = needs_second_factor(user, settings)
    return out


def _session(user: User, settings: Settings) -> SessionOut:
    return SessionOut(
        access_token=create_access_token(user.id, settings),
        expires_in=settings.access_token_ttl_minutes * 60,
        user=_user_out(user, settings),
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
    moves into the account.

    An account with a second factor sends the code of its authenticator (or a recovery
    code) too; without it the answer is 401 `second_factor_required`, and the page asks
    for the code. Wrong passwords in a row make the account wait: 429
    `too_many_attempts`, with the seconds to wait in `details`.
    """
    user = await service.authenticate(data.email, data.password, data.code, client_address(request))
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


@router.post("/auth/logout-everywhere", status_code=status.HTTP_204_NO_CONTENT)
async def logout_everywhere(
    request: Request,
    response: Response,
    user: AccountUser,
    service: AuthServiceDep,
    settings: SettingsDep,
) -> None:
    """End every session of the account, on every device, this one included."""
    _require_same_origin(request, settings)
    await service.end_every_session(user)
    _clear_refresh_cookie(response, settings)
    _clear_dev_cookie(response, settings)


# ----------------------------------------------------------------------- passwords


@router.post("/auth/password", response_model=SessionOut)
async def change_password(
    data: PasswordChangeIn,
    request: Request,
    response: Response,
    user: AccountUser,
    service: AuthServiceDep,
    settings: SettingsDep,
) -> SessionOut:
    """Choose another password, knowing the current one. Every session of the account
    ends; this browser gets a new one. The owner is told by mail."""
    _require_same_origin(request, settings)
    await service.change_password(user, data.current_password, data.new_password)
    _set_refresh_cookie(response, await service.sessions.issue(user.id), settings)
    return _session(user, settings)


@router.post("/auth/password-reset", status_code=status.HTTP_204_NO_CONTENT)
async def request_password_reset(data: PasswordResetIn, service: AuthServiceDep) -> None:
    """Forgot the password: a link to choose a new one is mailed. The answer is the same
    whether or not the address has an account."""
    await service.request_password_reset(data.email)


@router.post("/auth/password-reset/verification", response_model=VerificationOut)
async def password_reset_verification(
    data: VerificationIn, service: AuthServiceDep
) -> VerificationOut:
    """Whose password a reset link is for. Does not use the link up."""
    user = await service.verification(data.token, PURPOSE_RESET)
    return VerificationOut(
        email=user.email, display_name=user.display_name, password_required=True, handle=None
    )


@router.post("/auth/password-reset/confirm", status_code=status.HTTP_204_NO_CONTENT)
async def reset_password(data: PasswordResetConfirmIn, service: AuthServiceDep) -> None:
    """Choose the new password through the mailed link. Every session of the account ends.
    Nobody is signed in by this: an account with a second factor still needs its code."""
    await service.reset_password(data.token, data.password)


@router.post("/auth/confirm", response_model=ConfirmedOut)
async def confirm_it_is_you(
    data: ConfirmIn, user: AccountUser, service: AuthServiceDep, settings: SettingsDep
) -> ConfirmedOut:
    """Type the password again (and the code of the second factor, if the account has
    one) before changing other accounts. The token stands for it for a few minutes;
    wrong passwords make the account wait, as at sign-in."""
    await service.confirm_actor(user, data.password, data.code)
    return ConfirmedOut(
        token=create_confirmed_token(user.id, settings), expires_in=CONFIRMED_MINUTES * 60
    )


# ------------------------------------------------------------------- second factor


@router.post("/auth/second-factor/setup", response_model=SecondFactorSetupOut)
async def begin_second_factor(user: AccountUser, service: AuthServiceDep) -> SecondFactorSetupOut:
    """A new secret for the authenticator. It counts once a code of it is sent to
    `/auth/second-factor/enable`; asking again replaces it."""
    secret, uri = await service.begin_second_factor(user)
    return SecondFactorSetupOut(secret=secret, uri=uri)


@router.post("/auth/second-factor/enable", response_model=RecoveryCodesOut)
async def enable_second_factor(
    data: SecondFactorCodeIn, user: AccountUser, service: AuthServiceDep
) -> RecoveryCodesOut:
    """Switch the second factor on with a code of the authenticator. The answer holds the
    recovery codes, shown this once. Removing the factor is done from the server."""
    return RecoveryCodesOut(recovery_codes=await service.enable_second_factor(user, data.code))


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
    request: Request,
    response: Response,
    service: AuthServiceDep,
    settings: SettingsDep,
    tool: Annotated[
        str | None, Query(max_length=32, description="`database`: the tool needs its permission")
    ] = None,
) -> None:
    """What the gateway asks before it passes a request on to a tool at dev.

    204 with the account's e-mail in `X-Auth-User` (Grafana signs that account in),
    401 otherwise. The account is read each time, so an account that stops being a
    developer, or is blocked, is out with its next request. The database (Adminer) is
    for root and developers holding `tools.database` only (`?tool=database`); an account
    that must set up its second factor gets into no tool before it has.
    """
    token = request.cookies.get(DEV_COOKIE)
    if not token:
        raise UnauthorizedError("no session for the tools", code="not_authenticated")
    user = await service.get_user(decode_dev_token(token, settings))
    if user.role not in _TOOL_ROLES or needs_second_factor(user, settings):
        raise UnauthorizedError("no session for the tools", code="not_authenticated")
    if tool == "database" and not user.subject.can(USE_DATABASE):
        raise UnauthorizedError("the database is not for this account", code="not_authenticated")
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
async def get_me(user: CurrentUser, settings: SettingsDep) -> UserOut:
    return _user_out(user, settings)


@router.patch("/users/me", response_model=UserOut)
async def update_me(
    patch: UserPatch, user: CurrentUser, service: AuthServiceDep, settings: SettingsDep
) -> UserOut:
    return _user_out(await service.update_user(user, patch), settings)
