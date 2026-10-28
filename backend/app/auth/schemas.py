from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import ConfigDict, EmailStr, Field

from app.auth.handles import Handle
from app.core.schema import CamelModel

Role = Literal["student", "teacher", "admin", "developer", "root", "guest"]
Permission = Literal[
    "moderation.users.decide",
    "moderation.content.decide",
    "help.edit",
    "seo.manage",
    "accounts.manage",
    "tools.database",
]
# What a manager may make of an account: root is made once, a guest is nobody's.
AssignableRole = Literal["student", "teacher", "admin", "developer"]
# The policy of passwords (auth/passwords.py): the schema takes what may be anybody's;
# the service refuses what this account may not have, saying why.
Password = Annotated[str, Field(min_length=8, max_length=128)]


class RegisterIn(CamelModel):
    """No password and no handle here: both are chosen after opening the link mailed
    to the address, so only whoever reads that mailbox can set them."""

    email: EmailStr
    display_name: str = Field(min_length=1, max_length=80)
    locale: str = Field(default="en", max_length=16)
    role: Literal["student", "teacher"] = Field(
        default="student",
        description="A student learns and can have teachers; a teacher writes courses and "
        "has students. Neither is also the other, and the choice is not the account's to "
        "change afterwards",
    )


class HandleOut(CamelModel):
    """A handle, and whether an account registering now could take it."""

    handle: str
    available: bool
    reason: Literal["taken", "reserved", "invalid"] | None = Field(
        default=None, description="Why not, when it is not available"
    )


class SiteOut(CamelModel):
    """Where the parts of the installation are, for pages that link from one to another."""

    subdomains: bool = Field(
        description="Each part has a host of its own. Otherwise all four addresses are one"
    )
    home: str = Field(description="The front page, signing in and registration")
    app: str = Field(description="Learning and the studio")
    admin: str = Field(description="Moderation and the accounts")
    dev: str = Field(description="What developers read: metrics, logs, documentation")


class RegisteredOut(CamelModel):
    """A link was mailed if the address can take one. The answer is the same whether
    or not the address already has an account."""

    email: str
    verification_required: bool = True


class LoginIn(CamelModel):
    email: EmailStr
    password: str = Field(max_length=128)
    code: str | None = Field(
        default=None,
        max_length=32,
        description="The code of the authenticator, or a recovery code, for an account with "
        "a second factor. Without it such an account is answered `second_factor_required`",
    )


class VerificationIn(CamelModel):
    token: str = Field(min_length=16, max_length=200)


class VerificationOut(CamelModel):
    """What a link from a confirmation mail is for."""

    email: str
    display_name: str
    password_required: bool = Field(
        description="The account has no password yet: one must be sent with the confirmation"
    )
    handle: str | None = Field(
        description="With `passwordRequired`: a free handle made from the name, which the "
        "account gets unless another is sent. Otherwise the handle it has"
    )


class VerifyEmailIn(CamelModel):
    token: str = Field(min_length=16, max_length=200)
    password: str | None = Field(
        default=None,
        min_length=8,
        max_length=128,
        description="Required when the account has no password yet, refused otherwise",
    )
    handle: Handle | None = Field(
        default=None,
        description="The account in addresses, chosen with the password; made from the "
        "name when left out. It cannot be changed afterwards. Refused for an account "
        "that already has one",
    )


class ResendVerificationIn(CamelModel):
    email: EmailStr


class UserOut(CamelModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    handle: str | None = Field(
        description="The account in addresses: /{handle}/{course}/{lesson}. None for a guest"
    )
    locale: str
    role: Role = Field(
        description="The one role of the account: which interface it gets. `guest`: public "
        "lessons tried without an account, see POST /auth/guest"
    )
    permissions: list[Permission] = Field(
        description="What this account may do beyond its role. Root holds every permission"
    )
    settings: dict[str, Any]
    second_factor: bool = Field(description="Whether the account has a second factor set up")
    second_factor_required: bool = Field(
        default=False,
        description="The account must set up a second factor before it may do anything else",
    )


class UserPatch(CamelModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=80)
    locale: str | None = Field(default=None, max_length=16)
    settings: dict[str, Any] | None = None


class GuestIn(CamelModel):
    locale: str = Field(default="en", max_length=16)


class SessionOut(CamelModel):
    """The access token lives in client memory; the refresh token travels in a cookie."""

    access_token: str
    expires_in: int = Field(description="Access token lifetime in seconds")
    user: UserOut


class VerifiedOut(CamelModel):
    """The address is confirmed. Whoever set the password with it is signed in at once."""

    session: SessionOut | None = Field(
        description="Present when the password was set by this request; otherwise sign in"
    )


# --------------------------------------------------------------- access management


class AccountOut(CamelModel):
    """An account as those who manage the accounts see it."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    handle: str | None = Field(description="None until the account's link has been opened")
    role: Role
    permissions: list[Permission]
    created_at: datetime
    email_verified: bool
    disabled: bool
    blocked: bool
    second_factor: bool


class AccountPageOut(CamelModel):
    items: list[AccountOut]
    next_cursor: str | None = None


class PermissionsIn(CamelModel):
    permissions: list[Permission] = Field(
        description="The full set of attributes of this account; each must be made for its role"
    )


class AccountIn(CamelModel):
    """A new account. Its owner chooses the password through the link mailed to it."""

    email: EmailStr
    display_name: str = Field(min_length=1, max_length=80)
    role: AssignableRole
    locale: str = Field(default="ru", max_length=16)


class RoleIn(CamelModel):
    role: AssignableRole


class AuditEventOut(CamelModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    at: datetime
    actor_email: str | None = Field(description="None: done from the server")
    action: str
    target_email: str | None
    details: dict[str, Any]
    ip: str | None


class AuditPageOut(CamelModel):
    items: list[AuditEventOut]
    next_before: datetime | None = Field(
        default=None, description="Pass as `before` for the next, older page"
    )


class ConfirmIn(CamelModel):
    password: str = Field(max_length=128)
    code: str | None = Field(default=None, max_length=32, description="With a second factor")


class ConfirmedOut(CamelModel):
    token: str = Field(description="Send as X-Confirm-Token with changes to other accounts")
    expires_in: int = Field(description="Seconds it counts for")


# ------------------------------------------------------------------------ passwords


class PasswordChangeIn(CamelModel):
    current_password: str = Field(max_length=128)
    new_password: Password


class PasswordResetIn(CamelModel):
    email: EmailStr


class PasswordResetConfirmIn(CamelModel):
    token: str = Field(min_length=16, max_length=200)
    password: Password


# -------------------------------------------------------------------- second factor


class SecondFactorSetupOut(CamelModel):
    secret: str = Field(description="To type into the authenticator by hand")
    uri: str = Field(description="otpauth:// address: for a QR code, or opened on the phone")


class SecondFactorCodeIn(CamelModel):
    code: str = Field(min_length=6, max_length=32)


class RecoveryCodesOut(CamelModel):
    recovery_codes: list[str] = Field(
        description="Each opens the account once, without the phone. Shown this once"
    )
