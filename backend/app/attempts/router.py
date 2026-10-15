from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Header, Query

from app.attempts.history import history
from app.attempts.schemas import (
    AnswerIn,
    AnswerOut,
    AttemptOut,
    AttemptStart,
    HistoryPageOut,
)
from app.attempts.service import AttemptServiceDep
from app.auth.deps import AccountUser, CurrentUser
from app.core.db import SessionDep

router = APIRouter(prefix="/attempts", tags=["attempts"])

LangQuery = Annotated[
    str | None, Query(description="Language of prompts; defaults to the account's language")
]


@router.post("", response_model=AttemptOut)
async def start_attempt(
    data: AttemptStart, user: CurrentUser, service: AttemptServiceDep, lang: LangQuery = None
) -> AttemptOut:
    """Open an attempt, or resume the one already open for this target."""
    return await service.start(user.subject, data, lang or user.locale)


@router.get("", response_model=HistoryPageOut)
async def list_history(
    user: AccountUser,
    session: SessionDep,
    kind: Annotated[Literal["lesson_test", "topic_check"] | None, Query()] = None,
    target_id: Annotated[
        str | None, Query(alias="targetId", max_length=264, description="One lesson or topic")
    ] = None,
    cursor: Annotated[int, Query(ge=0, le=100_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    lang: LangQuery = None,
) -> HistoryPageOut:
    """The history: every finished run of a lesson test or topic check, latest first.

    A lesson can be taken any number of times; each run is kept and listed here. A
    guest has none to show: its runs become history in the account it signs in to.
    """
    locale = (lang or user.locale or "en").split("-")[0].lower()
    return await history(
        session, user.id, locale=locale, kind=kind, target_id=target_id, offset=cursor, limit=limit
    )


@router.get("/{attempt_id}", response_model=AttemptOut)
async def get_attempt(
    attempt_id: uuid.UUID, user: CurrentUser, service: AttemptServiceDep, lang: LangQuery = None
) -> AttemptOut:
    return await service.get(user.id, attempt_id, lang or user.locale)


@router.post("/{attempt_id}/answers", response_model=AnswerOut)
async def submit_answer(
    attempt_id: uuid.UUID,
    data: AnswerIn,
    user: CurrentUser,
    service: AttemptServiceDep,
    idempotency_key: Annotated[str | None, Header(max_length=64)] = None,
) -> AnswerOut:
    """Grade one answer. Repeating a request with the same Idempotency-Key is harmless."""
    return await service.answer(user.id, attempt_id, data, idempotency_key)


@router.post("/{attempt_id}/finish", response_model=AttemptOut)
async def finish_attempt(
    attempt_id: uuid.UUID, user: CurrentUser, service: AttemptServiceDep, lang: LangQuery = None
) -> AttemptOut:
    """Close the attempt and return every item with its grade and solution."""
    return await service.finish(user.id, attempt_id, lang or user.locale)
