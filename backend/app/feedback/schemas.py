from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import ConfigDict, EmailStr, Field, field_validator

from app.core.schema import CamelModel

Kind = Literal["bug", "idea", "other"]


class FeedbackIn(CamelModel):
    kind: Kind = Field(description="An error met, an idea, or anything else")
    message: str = Field(min_length=3, max_length=4000)
    page: str = Field(default="", max_length=500, description="The address of the page it is about")
    contact: EmailStr | None = Field(
        default=None,
        description="Where to answer somebody without an account; an account's own address is used",
    )
    locale: str = Field(default="en", max_length=8)

    @field_validator("message")
    @classmethod
    def _text(cls, value: str) -> str:
        text = value.strip()
        if len(text) < 3:
            raise ValueError("say a little more")
        return text


class FeedbackSentOut(CamelModel):
    id: uuid.UUID
    created_at: datetime


class FeedbackAuthorOut(CamelModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    display_name: str
    email: str


class FeedbackItemOut(CamelModel):
    id: uuid.UUID
    created_at: datetime
    kind: Kind
    message: str
    page: str
    contact: str
    locale: str
    author: FeedbackAuthorOut | None = Field(
        description="The account that wrote it; None for a visitor without one, or a gone account"
    )
    role: str | None = Field(
        description="The writer's role then; None: a visitor without a session"
    )
    notified: bool = Field(description="Whether the copy reached the team's chat")
    handled_at: datetime | None


class FeedbackPageOut(CamelModel):
    items: list[FeedbackItemOut]
    next_cursor: int | None = None
    open: int = Field(description="How many are not handled yet, of every page")


class FeedbackPatch(CamelModel):
    handled: bool
