"""What search engines read of an installation, and the page "SEO" that sets it."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.auth.audit import AuditEvent
from app.auth.permissions import MANAGE_SEO
from app.content.catalog_store import PRIVATE, CourseRow
from app.core.config import Settings
from app.core.db import Database
from app.seo.service import SETTINGS_CHANGED
from tests.api.test_help import admin
from tests.conftest import COURSE

pytestmark = pytest.mark.db

API = "/api/v1/seo"
LESSON = f"{COURSE}/notes-on-the-staff"


@pytest.fixture
def hosts(app: FastAPI, settings: Settings) -> Iterator[None]:
    """The installation with hosts of its own, that may be indexed: production."""
    app.state.settings = settings.model_copy(
        update={
            "seo_indexing": True,
            "base_domain": "example.com",
            "public_url": "https://example.com",
        }
    )
    yield
    app.state.settings = settings


async def fragment(client: httpx.AsyncClient, kind: str, page: str, host: str) -> str:
    response = await client.get(
        f"{API}/fragment/{kind}", headers={"Host": host, "X-Original-URI": page}
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/html")
    return response.text


async def test_nothing_is_indexed_where_the_environment_does_not_allow_it(
    client: httpx.AsyncClient,
) -> None:
    robots = await client.get(f"{API}/robots.txt")
    assert robots.text == "User-agent: *\nDisallow: /\n"
    assert (await client.get(f"{API}/sitemap.xml")).status_code == 404
    head = await fragment(client, "head", f"/{COURSE}", "testserver")
    assert 'content="noindex, nofollow"' in head


@pytest.mark.usefixtures("hosts")
async def test_each_host_has_its_own_robots_and_sitemap(client: httpx.AsyncClient) -> None:
    app_robots = await client.get(f"{API}/robots.txt", headers={"Host": "app.example.com"})
    assert "Sitemap: https://app.example.com/sitemap.xml" in app_robots.text
    assert "Disallow: /studio" in app_robots.text
    team = await client.get(f"{API}/robots.txt", headers={"Host": "admin.example.com"})
    assert team.text == "User-agent: *\nDisallow: /\n"

    sitemap = (await client.get(f"{API}/sitemap.xml", headers={"Host": "app.example.com"})).text
    assert f"<loc>https://app.example.com/{COURSE}?lang=ru</loc>" in sitemap
    assert f"<loc>https://app.example.com/{LESSON}?lang=zh</loc>" in sitemap
    assert 'hreflang="en" href="https://app.example.com/glossary?lang=en"' in sitemap
    assert "/test" not in sitemap
    # The front page is another host's.
    assert "https://example.com/ru/" not in sitemap

    front = (await client.get(f"{API}/sitemap.xml", headers={"Host": "example.com"})).text
    assert "<loc>https://example.com/ru/</loc>" in front
    assert "<loc>https://example.com/en/privacy/</loc>" in front
    assert COURSE not in front

    assert (
        await client.get(f"{API}/sitemap.xml", headers={"Host": "dev.example.com"})
    ).status_code == 404


@pytest.mark.usefixtures("hosts")
async def test_a_private_course_is_neither_in_the_sitemap_nor_described(
    client: httpx.AsyncClient, app: FastAPI
) -> None:
    database: Database = app.state.db
    async with database.session_factory() as session, session.begin():
        course = await session.get(CourseRow, COURSE)
        assert course is not None
        course.visibility = PRIVATE
    sitemap = (await client.get(f"{API}/sitemap.xml", headers={"Host": "app.example.com"})).text
    assert COURSE not in sitemap
    head = await fragment(client, "head", f"/{LESSON}", "app.example.com")
    assert "noindex" in head
    assert "canonical" not in head
    assert await fragment(client, "body", f"/{LESSON}", "app.example.com") == ""


@pytest.mark.usefixtures("hosts")
async def test_a_lesson_is_described_in_the_language_asked(client: httpx.AsyncClient) -> None:
    meta = await fragment(client, "meta", f"/{LESSON}?lang=ru", "app.example.com")
    assert "<title>Ноты на нотном стане · Сольфеджио: основы — EasyMusic</title>" in meta
    assert '<meta name="description"' in meta

    head = await fragment(client, "head", f"/{LESSON}?lang=ru", "app.example.com")
    assert "noindex" not in head
    url = f"https://app.example.com/{LESSON}"
    assert f'<link rel="canonical" href="{url}?lang=ru" />' in head
    for locale in ("en", "ru", "zh"):
        assert f'hreflang="{locale}" href="{url}?lang={locale}"' in head
    assert '"@type":"LearningResource"' in head
    assert '<meta property="og:locale" content="ru_RU" />' in head

    body = await fragment(client, "body", f"/{LESSON}?lang=ru", "app.example.com")
    assert body.startswith('<main class="seo-page" lang="ru"')
    assert "<h1>Ноты на нотном стане</h1>" in body
    # The theory is there in words, its music tokens named.
    assert "{{" not in body
    assert "соль первой октавы" in body


@pytest.mark.usefixtures("hosts")
async def test_the_course_lists_its_lessons_and_tests_are_not_indexed(
    client: httpx.AsyncClient,
) -> None:
    body = await fragment(client, "body", f"/{COURSE}?lang=en", "app.example.com")
    assert "<h1>Solfeggio: the basics</h1>" in body
    assert f'<a href="/{LESSON}?lang=en">Notes on the staff</a>' in body
    head = await fragment(client, "head", f"/{COURSE}", "app.example.com")
    assert '"@type":"Course"' in head

    for page in (
        f"/{LESSON}/test",
        f"/{COURSE}/topics/notation-basics/check",
        "/studio",
        "/nope/nope",
    ):
        assert "noindex" in await fragment(client, "head", page, "app.example.com"), page


@pytest.mark.usefixtures("hosts")
async def test_the_hub_glossary_and_help_are_described(client: httpx.AsyncClient) -> None:
    hub = await fragment(client, "body", "/?lang=ru", "app.example.com")
    assert "Сольфеджио: основы" in hub
    glossary = await fragment(client, "meta", "/glossary?lang=zh", "app.example.com")
    assert "音乐术语表" in glossary
    help_index = await fragment(client, "body", "/help", "app.example.com")
    assert "<h1>Help</h1>" in help_index


@pytest.mark.usefixtures("hosts")
async def test_the_front_page_keeps_its_own_texts_until_the_page_seo_writes_them(
    client: httpx.AsyncClient, app: FastAPI
) -> None:
    assert await fragment(client, "meta", "/ru/", "example.com") == ""
    head = await fragment(client, "head", "/ru/", "example.com")
    assert '<link rel="canonical" href="https://example.com/ru/" />' in head
    assert 'hreflang="x-default" href="https://example.com/"' in head
    assert '"@type":"WebSite"' in head

    manager = await admin(app, "seo@example.com", MANAGE_SEO)
    saved = await client.put(
        f"{API}/settings",
        headers=manager,
        json=settings_body(
            landingMeta={"ru": {"title": "Сольфеджио онлайн", "description": "Уроки & тесты"}}
        ),
    )
    assert saved.status_code == 200, saved.text
    meta = await fragment(client, "meta", "/ru/", "example.com")
    assert "<title>Сольфеджио онлайн</title>" in meta
    assert 'content="Уроки &amp; тесты"' in meta
    assert await fragment(client, "meta", "/en/", "example.com") == ""


def settings_body(**changes: Any) -> dict[str, Any]:
    return {
        "indexingEnabled": True,
        "yandexMetrikaId": None,
        "webvisor": False,
        "yandexVerification": None,
        "googleVerification": None,
        "landingMeta": {},
        **changes,
    }


async def test_only_root_and_those_given_seo_manage_change_the_settings(
    client: httpx.AsyncClient, app: FastAPI, root: dict[str, str], auth: dict[str, str]
) -> None:
    assert (await client.get(f"{API}/settings", headers=auth)).status_code == 403
    other_admin = await admin(app, "moderator@example.com")
    assert (await client.get(f"{API}/settings", headers=other_admin)).status_code == 403

    read = await client.get(f"{API}/settings", headers=root)
    assert read.status_code == 200
    assert read.json()["indexingAllowed"] is False
    assert read.json()["locales"] == ["en", "ru", "zh"]

    manager = await admin(app, "seo@example.com", MANAGE_SEO)
    body = settings_body(yandexMetrikaId=98765432, yandexVerification="abc123")
    saved = await client.put(f"{API}/settings", headers=manager, json=body)
    assert saved.status_code == 200, saved.text
    assert saved.json()["yandexMetrikaId"] == 98765432

    database: Database = app.state.db
    async with database.session_factory() as session:
        events = list(
            await session.scalars(select(AuditEvent).where(AuditEvent.action == SETTINGS_CHANGED))
        )
    assert len(events) == 1
    assert events[0].actor_email == "seo@example.com"
    assert events[0].details == {"changed": ["yandexMetrikaId", "yandexVerification"]}

    # Saved again unchanged: nothing to write in the journal.
    await client.put(f"{API}/settings", headers=manager, json=body)
    async with database.session_factory() as session:
        count = len(
            list(
                await session.scalars(
                    select(AuditEvent).where(AuditEvent.action == SETTINGS_CHANGED)
                )
            )
        )
    assert count == 1

    head = await fragment(client, "head", "/", "testserver")
    assert '"yandexMetrika":{"id":98765432,"webvisor":false}' in head
    assert 'name="yandex-verification" content="abc123"' in head


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        (
            {"landingMeta": {"ru": {"title": "Only a title", "description": ""}}},
            "landing_meta_incomplete",
        ),
        ({"landingMeta": {"de": {"title": "T", "description": "D"}}}, "unknown_locale"),
        ({"yandexVerification": "<script>"}, "validation_error"),
        ({"yandexMetrikaId": 0}, "validation_error"),
    ],
)
async def test_settings_that_make_no_sense_are_refused(
    client: httpx.AsyncClient, root: dict[str, str], changes: dict[str, Any], code: str
) -> None:
    response = await client.put(f"{API}/settings", headers=root, json=settings_body(**changes))
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == code


@pytest.mark.usefixtures("hosts")
async def test_the_page_seo_can_close_an_installation_that_is_open(
    client: httpx.AsyncClient, root: dict[str, str]
) -> None:
    saved = await client.put(
        f"{API}/settings", headers=root, json=settings_body(indexingEnabled=False)
    )
    assert saved.status_code == 200, saved.text
    robots = await client.get(f"{API}/robots.txt", headers={"Host": "app.example.com"})
    assert robots.text == "User-agent: *\nDisallow: /\n"
    assert "noindex" in await fragment(client, "head", f"/{COURSE}", "app.example.com")
