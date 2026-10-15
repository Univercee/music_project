from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import ConfigDict, EmailStr, Field

from app.auth.handles import Handle
from app.core.schema import CamelModel

Role = Literal["student", "teacher", "admin", "developer", "root", "guest"]
Permission = Literal["moderation.users.decide", "moderation.content.decide", "help.edit"]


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
        description="What this account may decide as an admin. Root holds every permission"
    )
    settings: dict[str, Any]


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
    """An account as root sees it when managing roles."""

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


class AccountPageOut(CamelModel):
    items: list[AccountOut]
    next_cursor: str | None = None


class PermissionsIn(CamelModel):
    permissions: list[Permission] = Field(description="The full set of attributes of this admin")
