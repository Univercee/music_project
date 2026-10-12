from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field

from app.core.schema import CamelModel

TargetKind = Literal["user", "course", "lesson"]
CaseStatus = Literal["open", "resolved"]
Decision = Literal["block", "dismiss", "lift"]


class CaseIn(CamelModel):
    target_kind: TargetKind
    target_id: str = Field(
        max_length=200,
        description="A user id, or the address of a course (`author/course`) or of a lesson "
        "(`author/course/lesson`). A lesson of a course stands for its course: content is "
        "moderated as a whole",
    )
    reason: str = Field(min_length=3, max_length=2000)


class DecisionIn(CamelModel):
    decision: Literal["block", "dismiss"]
    note: str | None = Field(
        default=None, max_length=2000, description="Shown to the user or author it concerns"
    )


class LiftIn(CamelModel):
    note: str | None = Field(default=None, max_length=2000)


class PersonOut(CamelModel):
    id: uuid.UUID
    name: str


class TargetOut(CamelModel):
    """What a case is about, as it is now."""

    kind: TargetKind
    id: str
    label: str = Field(description="The name of the user, or a title of the course or lesson")
    # For content: its author. For a user: nobody.
    owner: PersonOut | None = None
    email: str | None = Field(default=None, description="Of a user")
    blocked: bool
    exists: bool = True


class CaseOut(CamelModel):
    id: uuid.UUID
    target: TargetOut
    reason: str
    status: CaseStatus
    submitted_by: PersonOut | None
    created_at: datetime
    decision: Decision | None
    decided_by: PersonOut | None
    decided_at: datetime | None
    note: str | None
    can_decide: bool = Field(description="Whether the asking admin may decide cases of this kind")


class CasePageOut(CamelModel):
    items: list[CaseOut]
    next_cursor: str | None = None


class ModeratedUserOut(CamelModel):
    """An account as an admin sees it when looking for someone to report."""

    id: uuid.UUID
    display_name: str
    email: str
    role: str
    blocked: bool
    blocked_reason: str | None
    open_case: uuid.UUID | None = Field(description="The undecided case about this account, if any")


class ModeratedUserPageOut(CamelModel):
    items: list[ModeratedUserOut]
    next_cursor: str | None = None
