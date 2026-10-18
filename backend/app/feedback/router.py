"""Feedback: anybody writes; admins and root read the inbox."""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, status

from app.auth.deps import CurrentUser, MaybeUser, SettingsDep, require_role
from app.core.authz import ROLE_ADMIN, ROLE_ROOT
from app.core.db import SessionDep
from app.core.notify import Notifier
from app.feedback import service
from app.feedback.schemas import (
    FeedbackIn,
    FeedbackItemOut,
    FeedbackPageOut,
    FeedbackPatch,
    FeedbackSentOut,
)

router = APIRouter(prefix="/feedback", tags=["feedback"])
inbox_router = APIRouter(
    prefix="/feedback/inbox",
    tags=["feedback"],
    dependencies=[Depends(require_role(ROLE_ADMIN, ROLE_ROOT))],
)


def get_notifier(request: Request) -> Notifier:
    notifier: Notifier = request.app.state.notifier
    return notifier


@router.post("", response_model=FeedbackSentOut, status_code=status.HTTP_201_CREATED)
async def send_feedback(
    data: FeedbackIn,
    request: Request,
    background: BackgroundTasks,
    session: SessionDep,
    settings: SettingsDep,
    user: MaybeUser,
    notifier: Annotated[Notifier, Depends(get_notifier)],
) -> FeedbackSentOut:
    """Tell the team about an error, an idea, anything else: with an account or without.

    The message is stored at once; its copy goes to the team's chat after the answer,
    so that a chat that is slow or away keeps nobody waiting.
    """
    feedback = await service.submit(session, data, user)
    background.add_task(service.notify, request.app.state.db, notifier, settings, feedback.id)
    return FeedbackSentOut(id=feedback.id, created_at=feedback.created_at)


@inbox_router.get("", response_model=FeedbackPageOut)
async def list_feedback(
    session: SessionDep,
    state: Annotated[Literal["open", "handled", "all"], Query()] = "open",
    cursor: Annotated[int, Query(ge=0, le=100_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=service.MAX_PAGE)] = 20,
) -> FeedbackPageOut:
    """What people wrote, the newest first: those not handled yet, those handled, or all."""
    handled = None if state == "all" else state == "handled"
    return await service.inbox(session, handled=handled, offset=cursor, limit=limit)


@inbox_router.patch("/{feedback_id}", response_model=FeedbackItemOut)
async def mark_feedback(
    feedback_id: uuid.UUID, data: FeedbackPatch, session: SessionDep, user: CurrentUser
) -> FeedbackItemOut:
    """Mark a message handled, or open it again."""
    return await service.set_handled(session, feedback_id, data.handled, user)
