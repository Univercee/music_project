"""Application factory.

The process keeps no per-user state: sessions are JWTs and everything else, the
course content included, is in PostgreSQL. Any replica can therefore serve any
request. Content is the one thing held in memory, as a copy that each process
refreshes when the database says it has changed (see content/provider.py).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.routing import APIRoute

from app.admin.openapi import install_draft_schemas
from app.api import api_router
from app.content.provider import ContentProvider
from app.content.repository import FsDocuments, load_bundle
from app.content.store import seed_if_empty
from app.core.config import Settings, get_settings
from app.core.db import Database
from app.core.errors import ErrorResponse, install_error_handlers
from app.core.observability import configure_logging, install_observability


def _operation_id(route: APIRoute) -> str:
    return route.name


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        database = Database(settings)
        app.state.settings = settings
        app.state.db = database
        try:
            # A new installation takes its content from the release's content directory.
            # After that the database is the source of truth and the directory is ignored.
            seed = load_bundle(FsDocuments(settings.content_dir)).documents
            await seed_if_empty(database.session_factory, seed)
            provider = ContentProvider(database, settings.content_refresh_seconds)
            await provider.get()
            app.state.content = provider
            yield
        finally:
            await database.dispose()

    app = FastAPI(
        title="FiftyMinutesLearn API",
        version="0.2.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        generate_unique_id_function=_operation_id,
        responses={
            401: {"model": ErrorResponse},
            403: {"model": ErrorResponse},
            404: {"model": ErrorResponse},
            409: {"model": ErrorResponse},
            422: {"model": ErrorResponse},
        },
    )
    install_error_handlers(app)
    install_observability(app)
    app.include_router(api_router)
    install_draft_schemas(app)
    return app
