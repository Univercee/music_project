from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field

from app.core.schema import CamelModel


class InviteOut(CamelModel):
    """An invitation that can still be used: by one student, once."""

    code: str
    created_at: datetime
    expires_at: datetime = Field(description="A week after it was made")


class PersonOut(CamelModel):
    id: uuid.UUID
    name: str


class InvitePreviewOut(CamelModel):
    """What an invitation says to the signed-in account that opened it."""

    teacher: PersonOut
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
