"""Submissions API: a learner sending results, and a teacher's inbox."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.auth.deps import AccountUser, CurrentUser, require_role
from app.auth.models import User
from app.core.authz import ROLE_STUDENT, ROLE_TEACHER
from app.submissions.schemas import (
    AttemptSubmissionsOut,
    InboxDetailOut,
    InboxItemOut,
    InboxPageOut,
    MySubmissionOut,
    ReviewIn,
    SendIn,
)
from app.submissions.service import SubmissionDep

router = APIRouter(tags=["submissions"])
inbox_router = APIRouter(
    prefix="/teaching/inbox",
    tags=["submissions"],
    dependencies=[Depends(require_role(ROLE_TEACHER))],
)

LangQuery = Annotated[
    str | None, Query(description="Language of titles and prompts; defaults to the account's")
]


def _locale(lang: str | None, user: User) -> str:
    return (lang or user.locale or "en").split("-")[0].lower()


@router.get("/attempts/{attempt_id}/submissions", response_model=AttemptSubmissionsOut)
async def get_attempt_submissions(
    attempt_id: uuid.UUID, user: AccountUser, service: SubmissionDep
) -> AttemptSubmissionsOut:
    """Which teachers one of the asker's attempts was sent to, and whether it can be sent."""
    return await service.of_attempt(user.id, attempt_id)


@router.post(
    "/attempts/{attempt_id}/submissions",
    response_model=AttemptSubmissionsOut,
    dependencies=[Depends(require_role(ROLE_STUDENT))],
)
async def send_attempt(
    attempt_id: uuid.UUID, data: SendIn, user: CurrentUser, service: SubmissionDep
) -> AttemptSubmissionsOut:
    """Send a finished test of public content to some of the asker's own teachers.

    For students: nobody else has teachers.

    Results of private content are not sent this way: they go to its author when
    the test is finished.
    """
    return await service.send(user.id, attempt_id, data.teacher_ids)


@router.get("/me/submissions", response_model=list[MySubmissionOut])
async def list_my_submissions(user: AccountUser, service: SubmissionDep) -> list[MySubmissionOut]:
    """Everything the asker's results were sent to, with what the teachers answered."""
    return await service.mine(user.id)


@inbox_router.get("", response_model=InboxPageOut)
async def get_inbox(
    user: CurrentUser,
    service: SubmissionDep,
    reviewed: Annotated[bool | None, Query(description="Only reviewed, or only waiting")] = None,
    student_id: Annotated[uuid.UUID | None, Query(alias="studentId")] = None,
    cursor: Annotated[int, Query(ge=0, le=100_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    lang: LangQuery = None,
) -> InboxPageOut:
    """Results sent to the teacher, newest first."""
    return await service.inbox(
        user.id,
        locale=_locale(lang, user),
        reviewed=reviewed,
        student_id=student_id,
        offset=cursor,
        limit=limit,
    )


@inbox_router.get("/{submission_id}", response_model=InboxDetailOut)
async def get_inbox_item(
    submission_id: uuid.UUID, user: CurrentUser, service: SubmissionDep, lang: LangQuery = None
) -> InboxDetailOut:
    """A received result with every question, answer and solution."""
    return await service.detail(user.id, submission_id, lang or user.locale, _locale(lang, user))


@inbox_router.patch("/{submission_id}", response_model=InboxItemOut)
async def review_inbox_item(
    submission_id: uuid.UUID,
    data: ReviewIn,
    user: CurrentUser,
    service: SubmissionDep,
    lang: LangQuery = None,
) -> InboxItemOut:
    """Mark a result reviewed, or leave a comment for the student."""
    return await service.review(user.id, submission_id, data, _locale(lang, user))
