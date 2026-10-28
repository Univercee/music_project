"""Composition of the versioned HTTP API."""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy import text

from app.attempts.guests import adopt_attempts
from app.attempts.hooks import on_finished
from app.attempts.router import router as attempts_router
from app.auth.access_router import router as access_router
from app.auth.hooks import on_guest_merged, on_role_changed
from app.auth.router import router as auth_router
from app.authoring.router import router as authoring_router
from app.content.router import router as content_router
from app.core.db import Database
from app.feedback.router import inbox_router as feedback_inbox_router
from app.feedback.router import router as feedback_router
from app.feedback.service import adopt_feedback
from app.help.router import router as help_router
from app.moderation.router import router as moderation_router
from app.progress.guests import adopt_progress
from app.progress.router import router as progress_router
from app.seo.router import router as seo_router
from app.submissions.router import inbox_router
from app.submissions.router import router as submissions_router
from app.submissions.service import send_to_author
from app.teaching.router import router as teaching_router
from app.teaching.router import teacher_router
from app.teaching.service import links_follow_the_role

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth_router)
api_router.include_router(access_router)
api_router.include_router(content_router)
api_router.include_router(attempts_router)
api_router.include_router(progress_router)
api_router.include_router(authoring_router)
api_router.include_router(moderation_router)
api_router.include_router(teacher_router)
api_router.include_router(teaching_router)
api_router.include_router(submissions_router)
api_router.include_router(inbox_router)
api_router.include_router(help_router)
api_router.include_router(feedback_router)
api_router.include_router(feedback_inbox_router)
api_router.include_router(seo_router)

# A finished test of private content goes to its author: see submissions.service.
on_finished(send_to_author)
# A teacher has students and a student has teachers; neither keeps them in another role.
on_role_changed(links_follow_the_role)
# What a guest did in public lessons moves into the account it signs in to: auth/guests.py.
on_guest_merged(adopt_attempts)
on_guest_merged(adopt_feedback)
on_guest_merged(adopt_progress)


class Health(BaseModel):
    status: str
    content_version: str | None = None


@api_router.get("/healthz", response_model=Health, tags=["health"])
async def healthz() -> Health:
    """Liveness: the process is up."""
    return Health(status="ok")


@api_router.get("/readyz", response_model=Health, tags=["health"])
async def readyz(request: Request) -> Health:
    """Readiness: the glossaries are loaded and the database answers."""
    database: Database = request.app.state.db
    async with database.engine.connect() as connection:
        await connection.execute(text("SELECT 1"))
    glossaries = await request.app.state.glossaries.get()
    return Health(status="ok", content_version=str(glossaries.revision))
