"""Shared fixtures.

Tests marked `db` need PostgreSQL. Point FML_TEST_DATABASE_URL at an empty database:

    docker compose up -d db
    docker compose exec db createdb -U fml fml_test
    FML_TEST_DATABASE_URL=postgresql+asyncpg://fml:fml@localhost:54329/fml_test pytest

Without the variable those tests are skipped and the pure unit tests still run.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, text

from app.attempts.models import Attempt
from app.content.repository import ContentBundle, FsContentRepository
from app.content.store import seed_if_empty
from app.core.config import Settings
from app.core.db import Base, Database
from app.exercises import registry
from app.main import create_app

TEST_DATABASE_URL = os.environ.get("FML_TEST_DATABASE_URL")
PASSWORD = "correct horse battery"
ADMIN_EMAIL = "admin@example.com"
LEARNER_EMAIL = "anna@example.com"


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    if TEST_DATABASE_URL:
        return
    skip = pytest.mark.skip(reason="FML_TEST_DATABASE_URL is not set")
    for item in items:
        if "db" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(scope="session")
def settings() -> Settings:
    return Settings(
        database_url=TEST_DATABASE_URL or "postgresql+asyncpg://unused/unused",
        secret_key="test-secret-key-that-is-long-enough",
        environment="test",
        log_level="WARNING",
        # Check the database for new content on every request: tests must not wait.
        content_refresh_seconds=0,
    )


@pytest.fixture(scope="session")
def bundle(settings: Settings) -> ContentBundle:
    """The real content of the repository, read from the content directory."""
    return FsContentRepository(settings.content_dir).load()


@pytest.fixture(scope="session")
async def app(settings: Settings) -> AsyncIterator[FastAPI]:
    schema = Database(settings)
    async with schema.engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    await schema.dispose()

    application = create_app(settings)
    async with application.router.lifespan_context(application):
        yield application


@pytest.fixture
async def client(app: FastAPI, bundle: ContentBundle) -> AsyncIterator[httpx.AsyncClient]:
    """A fresh browser-like client (own cookie jar) on an emptied database.

    Content is put back to the repository's seed too, so a test that edits it
    cannot affect the next one.
    """
    database: Database = app.state.db
    async with database.engine.begin() as connection:
        tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
        await connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    await seed_if_empty(database.session_factory, bundle.documents)
    await app.state.content.refresh()
    async with new_client(app) as http:
        yield http


def new_client(app: FastAPI) -> httpx.AsyncClient:
    """Another browser: a client with its own cookies."""
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver")


async def register(client: httpx.AsyncClient, email: str = LEARNER_EMAIL) -> dict[str, str]:
    """Create an account and return headers that authenticate as it."""
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PASSWORD, "displayName": "Anna", "locale": "en"},
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['accessToken']}"}


@pytest.fixture
async def admin(app: FastAPI, client: httpx.AsyncClient) -> dict[str, str]:
    """Headers of the administrator: the first account of the installation."""
    async with new_client(app) as browser:
        return await register(browser, ADMIN_EMAIL)


@pytest.fixture
async def auth(client: httpx.AsyncClient, admin: dict[str, str]) -> dict[str, str]:
    """Headers of an ordinary learner. The admin registered first, so this one is not it."""
    return await register(client)


async def solution_for(app: FastAPI, attempt_id: str, index: int) -> dict[str, Any]:
    """The correct answer to an item, read from the attempt's stored snapshot."""
    database: Database = app.state.db
    async with database.session_factory() as session:
        items = await session.scalar(
            select(Attempt.items).where(Attempt.id == uuid.UUID(attempt_id))
        )
    assert items is not None
    answer = registry.solution(registry.parse_spec(items[index]))
    return answer.model_dump(mode="json", by_alias=True)
