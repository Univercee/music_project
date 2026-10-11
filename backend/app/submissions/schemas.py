from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field

from app.attempts.schemas import AttemptOut, AttemptSummaryOut
from app.core.schema import CamelModel

Mode = Literal["auto", "manual"]


class PersonOut(CamelModel):
    id: uuid.UUID
    name: str


class SendIn(CamelModel):
    teacher_ids: list[uuid.UUID] = Field(
        min_length=1, max_length=20, description="Which of the asker's teachers to send it to"
    )


class SentOut(CamelModel):
    """One teacher an attempt was sent to, and what came back."""

    id: uuid.UUID
    teacher: PersonOut
    mode: Mode
    created_at: datetime
    reviewed_at: datetime | None
    comment: str | None


class AttemptSubmissionsOut(CamelModel):
    """Where one attempt went."""

    automatic: bool = Field(
        description="It was a test of private content: the result went to its author by itself"
    )
    can_send: bool = Field(
        description="The learner may send it to their teachers: finished, of public content"
    )
    sent: list[SentOut]


class MySubmissionOut(CamelModel):
    """A line of the learner's own list: which attempt went to whom."""

    attempt_id: uuid.UUID
    sent: SentOut


class InboxItemOut(CamelModel):
    """A result in a teacher's inbox."""

    id: uuid.UUID
    student: PersonOut
    attempt: AttemptSummaryOut
    mode: Mode
    created_at: datetime
    reviewed_at: datetime | None
    comment: str | None


class InboxPageOut(CamelModel):
    items: list[InboxItemOut]
    next_cursor: str | None = None
    unreviewed: int = Field(description="How many results still wait for the teacher")


class InboxDetailOut(CamelModel):
    """A received result with every question, answer and solution."""

    item: InboxItemOut
    attempt: AttemptOut


class ReviewIn(CamelModel):
    """Only what is given changes."""

    reviewed: bool | None = None
    comment: str | None = Field(default=None, max_length=4000)
