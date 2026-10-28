"""Application factory.

The process keeps no per-user state: sessions are JWTs and everything else, the
content included, is in PostgreSQL. Any replica can therefore serve any request.
Content is the one thing held in memory, as loaded copies that each process
reuses only while the database says they are current (see content/provider.py).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.routing import APIRoute

from app.api import api_router
from app.auth.bootstrap import ensure_accounts
from app.auth.cleanup import purge_periodically
from app.auth.models import OFFICIAL_USER_ID
from app.authoring import checks
from app.authoring.openapi import install_draft_schemas
from app.content.provider import ContentCache, GlossaryProvider
from app.content.repository import course_directories, fs_documents, load_bundle
from app.content.seed import seed_content
from app.core import metrics
from app.core.config import Settings, get_settings
from app.core.db import Database
from app.core.error_reporting import configure_error_reporting
from app.core.errors import ErrorResponse, install_error_handlers
from app.core.mail import Mailer, build_mailer
from app.core.notify import Notifier, build_notifier
from app.core.observability import configure_logging, install_observability
from app.help.seed import read_help_files, seed_help
from app.seo.service import SeoSettingsCache


def _operation_id(route: APIRoute) -> str:
    return route.name


# The release, as the API, the metrics and the reports of failures name it.
RELEASE = "0.31.2"


def create_app(
    settings: Settings | None = None, mailer: Mailer | None = None, notifier: Notifier | None = None
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    configure_error_reporting(settings, release=RELEASE)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        database = Database(settings)
        app.state.settings = settings
        app.state.db = database
        app.state.mailer = mailer or build_mailer(settings)
        # Where what people report is copied: the team's Telegram chat (core/notify.py).
        app.state.notifier = notifier or build_notifier(settings)
        metrics.BUILD_INFO.labels(app.version).set(1)
        cleanup: asyncio.Task[None] | None = None
        try:
            # The root account and the author of the official course, on first start.
            await ensure_accounts(database.session_factory, settings, app.state.mailer)
            # A new installation takes its glossaries and the official course from the
            # release's content directory. After that the database is the source of
            # truth and the directory is ignored.
            first, *more = (
                load_bundle(fs_documents(path)).documents
                for path in course_directories(settings.content_dir)
            )
            await seed_content(database.session_factory, first, OFFICIAL_USER_ID, more)
            # The documentation starts from the release's articles; see help/seed.py.
            await seed_help(
                database.session_factory, read_help_files(settings.content_dir / "help")
            )
            app.state.glossaries = GlossaryProvider(database, settings.content_refresh_seconds)
            await app.state.glossaries.get()
            app.state.content_cache = ContentCache(settings.content_cache_size)
            # The settings of the page "SEO", read on every page shown: see seo/service.py.
            app.state.seo_cache = SeoSettingsCache(settings.seo_settings_ttl_seconds)
            checks.configure(settings.authoring_validation_concurrency)
            # Registrations whose link expired unopened are forgotten: see auth/cleanup.py.
            if settings.registration_cleanup_minutes > 0:
                cleanup = asyncio.create_task(
                    purge_periodically(database.session_factory, settings, app.state.mailer)
                )
            yield
        finally:
            if cleanup is not None:
                cleanup.cancel()
                with suppress(asyncio.CancelledError):
                    await cleanup
            await database.dispose()

    app = FastAPI(
        title=f"{settings.app_name} API",
        version=RELEASE,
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
