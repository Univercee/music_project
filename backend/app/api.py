"""Composition of the versioned HTTP API."""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy import text

from app.admin.router import router as admin_router
from app.attempts.router import router as attempts_router
from app.auth.router import router as auth_router
from app.content.router import router as content_router
from app.core.db import Database
from app.progress.router import router as progress_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth_router)
api_router.include_router(content_router)
api_router.include_router(attempts_router)
api_router.include_router(progress_router)
api_router.include_router(admin_router)


class Health(BaseModel):
    status: str
    content_version: str | None = None


@api_router.get("/healthz", response_model=Health, tags=["health"])
async def healthz() -> Health:
    """Liveness: the process is up."""
    return Health(status="ok")


@api_router.get("/readyz", response_model=Health, tags=["health"])
async def readyz(request: Request) -> Health:
    """Readiness: content is loaded and the database answers."""
    database: Database = request.app.state.db
    async with database.engine.connect() as connection:
        await connection.execute(text("SELECT 1"))
    content = await request.app.state.content.get()
    return Health(status="ok", content_version=content.version)
