from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field

from app.core.schema import CamelModel


class InviteIn(CamelModel):
    expires_in_days: int | None = Field(
        default=30, ge=1, le=365, description="How long the code works; null for no limit"
    )


class InviteOut(CamelModel):
    code: str
    created_at: datetime
    expires_at: datetime | None
    uses: int = Field(description="How many accounts have joined through it")


class PersonOut(CamelModel):
    id: uuid.UUID
    name: str


class InvitePreviewOut(CamelModel):
    """What an invitation says to the signed-in account that opened it."""

    teacher: PersonOut
    own: bool = Field(description="The invitation is the asker's own")
    joined: bool = Field(description="The asker is this teacher's student already")


class StudentOut(CamelModel):
    id: uuid.UUID
    name: str
    email: str
    since: datetime


class TeacherOut(CamelModel):
    id: uuid.UUID
    name: str
    since: datetime


ResourceKind = Literal["course", "lesson"]


class GrantsOut(CamelModel):
    """Which of the author's students may see a private course or lesson."""

    student_ids: list[uuid.UUID]


class GrantsIn(CamelModel):
    student_ids: list[uuid.UUID] = Field(
        max_length=1000,
        description="The full set. Only the author's own students can be given access",
    )
