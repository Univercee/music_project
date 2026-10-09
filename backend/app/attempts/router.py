from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Query

from app.attempts.schemas import AnswerIn, AnswerOut, AttemptOut, AttemptStart
from app.attempts.service import AttemptServiceDep
from app.auth.deps import CurrentUser, is_admin
from app.auth.models import User
from app.content.service import ContentDep, ContentService

router = APIRouter(prefix="/attempts", tags=["attempts"])

LangQuery = Annotated[
    str | None, Query(description="Language of prompts; defaults to the account's language")
]


def _locale(content: ContentService, lang: str | None, user: User) -> str:
    return content.resolve_locale(lang or user.locale)


@router.post("", response_model=AttemptOut)
async def start_attempt(
    data: AttemptStart,
    user: CurrentUser,
    service: AttemptServiceDep,
    content: ContentDep,
    lang: LangQuery = None,
) -> AttemptOut:
    """Open an attempt, or resume the one already open for this target."""
    return await service.start(
        user.id, data, _locale(content, lang, user), unrestricted=is_admin(user)
    )


@router.get("/{attempt_id}", response_model=AttemptOut)
async def get_attempt(
    attempt_id: uuid.UUID,
    user: CurrentUser,
    service: AttemptServiceDep,
    content: ContentDep,
    lang: LangQuery = None,
) -> AttemptOut:
    return await service.get(user.id, attempt_id, _locale(content, lang, user))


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
    attempt_id: uuid.UUID,
    user: CurrentUser,
    service: AttemptServiceDep,
    content: ContentDep,
    lang: LangQuery = None,
) -> AttemptOut:
    """Close the attempt and return every item with its grade and solution."""
    return await service.finish(user.id, attempt_id, _locale(content, lang, user))
