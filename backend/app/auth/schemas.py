from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import ConfigDict, EmailStr, Field

from app.core.schema import CamelModel

Role = Literal["student", "teacher", "admin", "root"]
Permission = Literal["moderation.users.decide", "moderation.content.decide", "help.edit"]


class RegisterIn(CamelModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=80)
    locale: str = Field(default="en", max_length=16)
    role: Literal["student", "teacher"] = Field(
        default="student", description="A teacher can do everything a student can, and author"
    )


class RegisteredOut(CamelModel):
    """The account exists but cannot sign in until its e-mail is confirmed."""

    email: str
    verification_required: bool = True


class LoginIn(CamelModel):
    email: EmailStr
    password: str = Field(max_length=128)


class VerifyEmailIn(CamelModel):
    token: str = Field(min_length=16, max_length=200)


class ResendVerificationIn(CamelModel):
    email: EmailStr


class UserOut(CamelModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    locale: str
    role: Role = Field(description="The one role of the account: which interface it gets")
    roles: list[Role] = Field(
        deprecated=True, description="The role as a list; use `role`. Kept for one release"
    )
    permissions: list[Permission] = Field(
        description="What this account may decide as an admin. Root holds every permission"
    )
    settings: dict[str, Any]


class UserPatch(CamelModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=80)
    locale: str | None = Field(default=None, max_length=16)
    settings: dict[str, Any] | None = None


class SessionOut(CamelModel):
    """The access token lives in client memory; the refresh token travels in a cookie."""

    access_token: str
    expires_in: int = Field(description="Access token lifetime in seconds")
    user: UserOut


# --------------------------------------------------------------- access management


class AccountOut(CamelModel):
    """An account as root sees it when managing roles."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    role: Role
    permissions: list[Permission]
    created_at: datetime
    email_verified: bool
    disabled: bool
    blocked: bool


class AccountPageOut(CamelModel):
    items: list[AccountOut]
    next_cursor: str | None = None


class RoleIn(CamelModel):
    role: Literal["student", "teacher", "admin"] = Field(
        description="The role the account has from now on. `root` can be neither given nor taken"
    )


class PermissionsIn(CamelModel):
    permissions: list[Permission] = Field(description="The full set of attributes of this admin")
