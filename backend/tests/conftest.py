"""Shared fixtures.

Tests marked `db` need PostgreSQL. Point APP_TEST_DATABASE_URL at an empty database:

    docker compose up -d db
    docker compose exec db createdb -U easymusic easymusic_test
    export APP_TEST_DATABASE_URL=postgresql+asyncpg://easymusic:easymusic@localhost:54329/easymusic_test
    pytest

Without the variable those tests are skipped and the pure unit tests still run.
"""

from __future__ import annotations

import os
import re
import uuid
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, text

from app.attempts.models import Attempt
from app.auth.bootstrap import ensure_accounts
from app.auth.handles import RESERVED
from app.auth.models import OFFICIAL_USER_ID
from app.content.provider import ContentCache
from app.content.repository import ContentBundle, FsContentRepository
from app.content.seed import seed_content
from app.core.config import Settings
from app.core.db import Base, Database
from app.core.mail import MemoryMailer
from app.core.notify import MemoryNotifier
from app.exercises import registry
from app.main import create_app
from app.seo.service import SeoSettingsCache

TEST_DATABASE_URL = os.environ.get("APP_TEST_DATABASE_URL")
PASSWORD = "correct horse battery"
ROOT_EMAIL = "root@example.com"
ROOT_PASSWORD = "root password for tests"
OFFICIAL_EMAIL = "official@example.com"
OFFICIAL_PASSWORD = "official password for tests"
LEARNER_EMAIL = "anna@example.com"
# The official account is named after the product, and so is its handle; the course
# it publishes is the one in the content directory.
OFFICIAL_HANDLE = "easymusic"
COURSE = f"{OFFICIAL_HANDLE}/solfeggio-basics"


def handle_of(email: str) -> str:
    """The handle `register` gives an account: the name of its mailbox."""
    name = email.lower().split("@")[0].replace(".", "-").replace("_", "-")
    # Where that is not a handle anyone may have ("a", "admin"), something close.
    return name if len(name) >= 3 and name not in RESERVED else f"{name}-account"


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    if TEST_DATABASE_URL:
        return
    skip = pytest.mark.skip(reason="APP_TEST_DATABASE_URL is not set")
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
        root_email=ROOT_EMAIL,
        root_password=ROOT_PASSWORD,
        official_email=OFFICIAL_EMAIL,
        official_password=OFFICIAL_PASSWORD,
        public_url="http://testserver",
        # Tests ask for a second confirmation mail right after the first.
        email_resend_seconds=0,
        # Nothing is removed behind a test's back: tests that are about the removal
        # of expired registrations ask for it themselves.
        registration_cleanup_minutes=0,
        # Root and the admins of the tests have no second factor: the tests of the factor
        # switch the requirement on themselves.
        require_second_factor=False,
    )


@pytest.fixture(scope="session")
def mailer() -> MemoryMailer:
    """Where the application's mail ends up instead of a mail server."""
    return MemoryMailer()


@pytest.fixture(scope="session")
def notifier() -> MemoryNotifier:
    """Where the messages to the team's chat end up instead of Telegram."""
    return MemoryNotifier()


@pytest.fixture(scope="session")
def bundle(settings: Settings) -> ContentBundle:
    """The real content of the repository, read from the content directory."""
    return FsContentRepository(settings.content_dir).load()


@pytest.fixture(scope="session")
async def app(
    settings: Settings, mailer: MemoryMailer, notifier: MemoryNotifier
) -> AsyncIterator[FastAPI]:
    schema = Database(settings)
    async with schema.engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    await schema.dispose()

    application = create_app(settings, mailer, notifier)
    async with application.router.lifespan_context(application):
        yield application


@pytest.fixture
async def client(
    app: FastAPI, bundle: ContentBundle, settings: Settings, mailer: MemoryMailer
) -> AsyncIterator[httpx.AsyncClient]:
    """A fresh browser-like client (own cookie jar) on an installation as it is
    right after its first start: the root and the official account exist and
    wait for their e-mail to be confirmed, and nobody else does.

    Content is put back to the repository's seed too, so a test that edits it
    cannot affect the next one.
    """
    database: Database = app.state.db
    async with database.engine.begin() as connection:
        tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
        await connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    mailer.outbox.clear()
    await ensure_accounts(database.session_factory, settings, mailer)
    await seed_content(database.session_factory, bundle.documents, OFFICIAL_USER_ID)
    await app.state.glossaries.refresh()
    app.state.content_cache = ContentCache()
    app.state.seo_cache = SeoSettingsCache(0)
    async with new_client(app) as http:
        yield http


def new_client(app: FastAPI) -> httpx.AsyncClient:
    """Another browser: a client with its own cookies."""
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver")


def token_mailed_to(app: FastAPI, email: str) -> str:
    """The confirmation token in the latest mail to this address."""
    mailer: MemoryMailer = app.state.mailer
    found = re.search(r"token=([\w.~%-]+)", mailer.last_to(email).text)
    assert found, "the mail carries no confirmation link"
    return found.group(1)


async def confirm(
    client: httpx.AsyncClient,
    app: FastAPI,
    email: str,
    password: str | None = None,
    handle: str | None = None,
) -> dict[str, Any]:
    """Open the link that was mailed to this address, choosing a password (and, with
    it, a handle) if given one."""
    body = {"token": token_mailed_to(app, email)}
    if password is not None:
        body["password"] = password
    if handle is not None:
        body["handle"] = handle
    response = await client.post("/api/v1/auth/verify-email", json=body)
    assert response.status_code == 200, response.text
    confirmed: dict[str, Any] = response.json()
    return confirmed


async def sign_in(
    client: httpx.AsyncClient, email: str, password: str = PASSWORD
) -> dict[str, str]:
    """Sign in (the client keeps the session cookie) and return authenticating headers."""
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['accessToken']}"}


async def register(
    client: httpx.AsyncClient, email: str = LEARNER_EMAIL, role: str = "student"
) -> dict[str, str]:
    """Ask for an account, open the mailed link and choose a password and a handle
    there, which signs the client in (it keeps the session cookie); returns
    authenticating headers."""
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "displayName": "Anna", "locale": "en", "role": role},
    )
    assert response.status_code == 201, response.text
    app: FastAPI = client._transport.app  # type: ignore[attr-defined]
    # Named, so that addresses in tests do not depend on who registered first.
    confirmed = await confirm(client, app, email.lower(), PASSWORD, handle_of(email))
    session = confirmed["session"]
    return {"Authorization": f"Bearer {session['accessToken']}"}


@pytest.fixture
async def root(app: FastAPI, client: httpx.AsyncClient) -> dict[str, str]:
    """Headers of the root account, created at start-up from the settings. They confirm
    each change to an account with root's password, as the panel does after asking."""
    async with new_client(app) as browser:
        await confirm(browser, app, ROOT_EMAIL)
        headers = await sign_in(browser, ROOT_EMAIL, ROOT_PASSWORD)
        return {**headers, "X-Confirm-Password": ROOT_PASSWORD}


@pytest.fixture
async def author(app: FastAPI, client: httpx.AsyncClient) -> dict[str, str]:
    """Headers of the official account: the author of the seeded course."""
    async with new_client(app) as browser:
        await confirm(browser, app, OFFICIAL_EMAIL)
        return await sign_in(browser, OFFICIAL_EMAIL, OFFICIAL_PASSWORD)


@pytest.fixture
async def auth(client: httpx.AsyncClient) -> dict[str, str]:
    """Headers of an ordinary learner."""
    return await register(client)


def filled(node: Any, text: str = "Text") -> Any:
    """A template with every empty text written, as an author would."""
    if isinstance(node, dict):
        if "$t" in node:
            return {"$t": dict.fromkeys(node["$t"], text)}
        return {key: filled(value, text) for key, value in node.items()}
    return [filled(item, text) for item in node] if isinstance(node, list) else node


def titled(name: str) -> str:
    """A title that the application turns into this name: "my-lesson" -> "My lesson"."""
    return name.replace("-", " ").capitalize()


async def private_lesson(
    client: httpx.AsyncClient, teacher: dict[str, str], name: str = "my-lesson"
) -> str:
    """A teacher writes a lesson outside any course. Returns its address, which the
    application makes from the teacher's handle and the title: `teacher/-/my-lesson`."""
    templates = (
        await client.get("/api/v1/authoring/templates", headers=teacher, params={"locales": ["en"]})
    ).json()
    draft = filled(templates["lesson"])
    draft["title"]["$t"]["en"] = titled(name)
    saved = await client.post(
        "/api/v1/authoring/lessons",
        headers=teacher,
        json={"locales": ["en"], "defaultLocale": "en", "lesson": draft},
    )
    assert saved.status_code == 200, saved.text
    address: str = saved.json()["id"]
    assert address.endswith(f"/-/{name}"), address
    return address


async def private_course(
    client: httpx.AsyncClient, teacher: dict[str, str], name: str = "my-course"
) -> str:
    """A teacher starts a course. Returns its address: `teacher/my-course`."""
    created = await client.post(
        "/api/v1/authoring/courses",
        headers=teacher,
        json={"locales": ["en"], "defaultLocale": "en", "title": {"en": titled(name)}},
    )
    assert created.status_code == 201, created.text
    address: str = created.json()["id"]
    assert address.endswith(f"/{name}"), address
    return address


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
