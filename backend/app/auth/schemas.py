from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import ConfigDict, EmailStr, Field

from app.core.schema import CamelModel


class RegisterIn(CamelModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=80)
    locale: str = Field(default="en", max_length=16)


class LoginIn(CamelModel):
    email: EmailStr
    password: str = Field(max_length=128)


class UserOut(CamelModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    locale: str
    role: Literal["user", "admin"]
    settings: dict[str, Any]


class UserPatch(CamelModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=80)
    locale: str | None = Field(default=None, max_length=16)
    settings: dict[str, Any] | None = None


class SetupOut(CamelModel):
    """What anyone may know about the installation before signing in."""

    has_accounts: bool = Field(
        description="False until someone registers. That first account becomes the admin"
    )


class SessionOut(CamelModel):
    """The access token lives in client memory; the refresh token travels in a cookie."""

    access_token: str
    expires_in: int = Field(description="Access token lifetime in seconds")
    user: UserOut
