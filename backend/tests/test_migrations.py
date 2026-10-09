"""The migrations themselves, run on a scratch database: schema and the data step."""

from __future__ import annotations

import asyncio
import os
import uuid
from collections.abc import AsyncIterator, Callable
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.core.config import get_settings
from tests.conftest import TEST_DATABASE_URL

pytestmark = pytest.mark.db

BACKEND = Path(__file__).resolve().parents[1]
Migrate = Callable[[str], "asyncio.Future[None]"]


@pytest.fixture
async def scratch() -> AsyncIterator[tuple[AsyncEngine, Migrate]]:
    """An empty database that exists for one test, and a way to migrate it."""
    assert TEST_DATABASE_URL
    name = f"fml_migration_{uuid.uuid4().hex[:12]}"
    server = create_async_engine(TEST_DATABASE_URL, isolation_level="AUTOCOMMIT")
    async with server.connect() as connection:
        await connection.execute(text(f"CREATE DATABASE {name}"))
    url = make_url(TEST_DATABASE_URL).set(database=name).render_as_string(hide_password=False)
    engine = create_async_engine(url)

    def run(revision: str) -> None:
        # Alembic's environment reads the URL from the application settings.
        previous = os.environ.get("FML_DATABASE_URL")
        os.environ["FML_DATABASE_URL"] = url
        get_settings.cache_clear()
        try:
            command.upgrade(Config(str(BACKEND / "alembic.ini")), revision)
        finally:
            if previous is None:
                del os.environ["FML_DATABASE_URL"]
            else:
                os.environ["FML_DATABASE_URL"] = previous
            get_settings.cache_clear()

    try:
        # Alembic starts its own event loop, so it runs in a worker thread.
        yield engine, lambda revision: asyncio.ensure_future(asyncio.to_thread(run, revision))
    finally:
        await engine.dispose()
        async with server.connect() as connection:
            await connection.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
        await server.dispose()


async def add_user(engine: AsyncEngine, email: str) -> None:
    """Insert an account the way revision 0001 knew them: without a role."""
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO users (id, email, password_hash, display_name, locale, settings, "
                "created_at) VALUES (:id, :email, 'x', 'A', 'en', '{}', now())"
            ),
            {"id": uuid.uuid4(), "email": email},
        )


async def roles(engine: AsyncEngine) -> dict[str, str]:
    async with engine.connect() as connection:
        rows = await connection.execute(text("SELECT email, role FROM users"))
        return dict(rows.all())


async def test_the_only_account_of_an_installation_becomes_admin(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await migrate("0001")
    await add_user(engine, "owner@example.com")
    await migrate("head")
    assert await roles(engine) == {"owner@example.com": "admin"}


async def test_nobody_is_promoted_when_there_are_several_accounts(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await migrate("0001")
    await add_user(engine, "one@example.com")
    await add_user(engine, "two@example.com")
    await migrate("head")
    assert await roles(engine) == {"one@example.com": "user", "two@example.com": "user"}


async def test_an_empty_installation_migrates_and_existing_attempts_get_empty_texts(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await migrate("0001")
    await add_user(engine, "owner@example.com")
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO attempts (id, user_id, kind, target_id, content_version, seed, items, "
                "feedback_mode, pass_score, status, started_at) SELECT :id, id, 'practice', 'l/s', "
                "'v', 1, '[]', 'immediate', 1, 'finished', now() FROM users"
            ),
            {"id": uuid.uuid4()},
        )
    await migrate("head")
    async with engine.connect() as connection:
        assert (await connection.execute(text("SELECT texts FROM attempts"))).scalar_one() == {}
        tables = await connection.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        )
        assert {"content_documents", "content_meta"} <= {name for (name,) in tables}
