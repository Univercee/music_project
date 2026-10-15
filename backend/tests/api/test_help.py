"""The documentation inside the application: who reads what, who edits, how it is seeded."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.auth.models import AdminPermission, User
from app.auth.permissions import EDIT_HELP, MODERATE_CONTENT
from app.core.authz import ROLE_ADMIN
from app.core.config import Settings
from app.core.db import Database
from app.help.models import HelpArticle
from app.help.seed import HelpFileError, SeedArticle, parse_article, read_help_files, seed_help
from tests.conftest import new_client, register

API = "/api/v1"
Headers = dict[str, str]


def article(slug: str = "hub", locale: str = "en", **changes: Any) -> SeedArticle:
    values: dict[str, Any] = {
        "slug": slug,
        "locale": locale,
        "audience": "student",
        "position": 1,
        "title": f"{slug} in {locale}",
        "body": f"Text of {slug} in {locale}.\n",
    }
    return SeedArticle(**{**values, **changes})


async def seed(app: FastAPI, *articles: SeedArticle) -> int:
    database: Database = app.state.db
    return await seed_help(database.session_factory, list(articles))


async def admin(app: FastAPI, email: str, *permissions: str) -> Headers:
    """An admin, with the given attributes and no others."""
    async with new_client(app) as browser:
        headers = await register(browser, email)
        database: Database = app.state.db
        async with database.session_factory() as session, session.begin():
            user = await session.scalar(select(User).where(User.email == email))
            assert user is not None
            user.role = ROLE_ADMIN
            for permission in permissions:
                session.add(AdminPermission(user_id=user.id, permission=permission))
        return headers


@pytest.fixture
async def teacher(app: FastAPI, client: httpx.AsyncClient) -> Headers:
    async with new_client(app) as browser:
        return await register(browser, "teacher@example.com", role="teacher")


@pytest.fixture
async def editor(app: FastAPI, client: httpx.AsyncClient) -> Headers:
    return await admin(app, "editor@example.com", EDIT_HELP)


@pytest.fixture
async def library(app: FastAPI, client: httpx.AsyncClient) -> None:
    """Two articles for students and one for teachers, in a mix of languages."""
    await seed(
        app,
        article("hub", "en", position=1),
        article("hub", "ru", position=1),
        article("tests", "en", position=2),
        article("studio", "en", audience="teacher", position=1),
        article("studio", "ru", audience="teacher", position=1),
    )


pytestmark = pytest.mark.db


# ------------------------------------------------------------------------- reading


async def test_a_student_is_shown_the_articles_for_students(
    client: httpx.AsyncClient, auth: Headers, library: None
) -> None:
    index = (await client.get(f"{API}/help", headers=auth)).json()
    assert index["canEdit"] is False
    assert [(item["slug"], item["audience"]) for item in index["articles"]] == [
        ("hub", "student"),
        ("tests", "student"),
    ]
    # An article for teachers does not exist for a student: the same answer as a missing one.
    hidden = await client.get(f"{API}/help/studio", headers=auth)
    missing = await client.get(f"{API}/help/nothing", headers=auth)
    assert hidden.status_code == missing.status_code == 404
    assert hidden.json() == missing.json()
    assert hidden.json()["error"]["code"] == "help_not_found"


async def test_a_teacher_is_shown_both_audiences_students_first(
    client: httpx.AsyncClient, teacher: Headers, library: None
) -> None:
    index = (await client.get(f"{API}/help", headers=teacher)).json()
    assert [item["slug"] for item in index["articles"]] == ["hub", "tests", "studio"]
    assert index["canEdit"] is False
    studio = await client.get(f"{API}/help/studio", headers=teacher)
    assert studio.status_code == 200 and studio.json()["audience"] == "teacher"


async def test_an_article_comes_in_the_readers_language_or_the_nearest(
    client: httpx.AsyncClient, auth: Headers, library: None
) -> None:
    russian = (await client.get(f"{API}/help/hub", headers=auth, params={"lang": "ru"})).json()
    assert (russian["locale"], russian["title"]) == ("ru", "hub in ru")
    assert russian["body"] == "Text of hub in ru.\n" and russian["locales"] == ["en", "ru"]
    assert russian["version"] == 1 and russian["canEdit"] is False
    # A regional variant is its language; an unknown or missing one falls back to English.
    for lang, expected in (("ru-RU", "ru"), ("zh", "en"), ("xx", "en"), (None, "en")):
        params = {"lang": lang} if lang else {}
        got = (await client.get(f"{API}/help/hub", headers=auth, params=params)).json()
        assert got["locale"] == expected, lang
    # The table of contents falls back the same way, article by article.
    index = (await client.get(f"{API}/help", headers=auth, params={"lang": "ru"})).json()
    assert [(item["slug"], item["locale"]) for item in index["articles"]] == [
        ("hub", "ru"),
        ("tests", "en"),
    ]


async def test_an_article_only_in_another_language_is_still_shown(
    app: FastAPI, client: httpx.AsyncClient, auth: Headers
) -> None:
    await seed(app, article("only-zh", "zh"))
    got = (await client.get(f"{API}/help/only-zh", headers=auth, params={"lang": "ru"})).json()
    assert got["locale"] == "zh"
    # An editor asks for the very translation, and is told when there is none.
    exact = await client.get(
        f"{API}/help/only-zh", headers=auth, params={"lang": "ru", "exact": "true"}
    )
    assert exact.status_code == 404


async def test_without_an_account_the_documentation_is_the_students(
    client: httpx.AsyncClient, library: None
) -> None:
    index = (await client.get(f"{API}/help")).json()
    assert index["canEdit"] is False
    assert [item["slug"] for item in index["articles"]] == ["hub", "tests"]
    assert (await client.get(f"{API}/help/hub")).status_code == 200
    assert (await client.get(f"{API}/help/studio")).status_code == 404
    # Writing still needs an account.
    assert (await client.delete(f"{API}/help/hub")).status_code == 401


# ------------------------------------------------------------------------- editing

NEW = {"title": " Sharing ", "body": "How to **share**.", "audience": "teacher", "position": 7}


async def test_an_editor_writes_an_article_and_its_translations(
    client: httpx.AsyncClient, editor: Headers, teacher: Headers, auth: Headers, library: None
) -> None:
    created = await client.put(f"{API}/help/sharing/en", headers=editor, json=NEW)
    assert created.status_code == 200, created.text
    body = created.json()
    assert (body["title"], body["version"], body["locales"]) == ("Sharing", 1, ["en"])
    assert body["canEdit"] is True and body["audience"] == "teacher"

    russian = await client.put(
        f"{API}/help/sharing/ru",
        headers=editor,
        json={**NEW, "title": "Доступ", "body": "Как **делиться**."},
    )
    assert russian.json()["locales"] == ["en", "ru"] and russian.json()["version"] == 1

    # Teachers read it at once, in their language; students never see it.
    seen = (await client.get(f"{API}/help/sharing", headers=teacher, params={"lang": "ru"})).json()
    assert (seen["title"], seen["body"]) == ("Доступ", "Как **делиться**.")
    assert (await client.get(f"{API}/help/sharing", headers=auth)).status_code == 404
    index = (await client.get(f"{API}/help", headers=teacher)).json()
    assert [item["slug"] for item in index["articles"]] == ["hub", "tests", "studio", "sharing"]
    # An editor is shown everything, teacher or not.
    mine = (await client.get(f"{API}/help", headers=editor)).json()
    assert mine["canEdit"] is True and len(mine["articles"]) == 4


async def test_an_edit_names_the_version_it_started_from(
    client: httpx.AsyncClient, editor: Headers, library: None
) -> None:
    url = f"{API}/help/hub/en"
    edit = {"title": "The hub", "body": "New text.", "audience": "student", "position": 1}
    saved = await client.put(url, headers=editor, json={**edit, "baseVersion": 1})
    assert saved.status_code == 200 and saved.json()["version"] == 2

    # A second editor who also started from version 1 is told, and nothing is written.
    stale = await client.put(url, headers=editor, json={**edit, "body": "Theirs", "baseVersion": 1})
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "help_conflict"
    assert stale.json()["error"]["details"] == {"version": 2}
    # Saving over an existing translation as if it were new is the same mistake.
    blind = await client.put(url, headers=editor, json={**edit, "body": "Blind"})
    assert blind.status_code == 409
    assert (await client.get(f"{API}/help/hub", headers=editor)).json()["body"] == "New text."
    # Each translation has its own version: the Russian one is still at 1.
    russian = await client.put(
        f"{API}/help/hub/ru", headers=editor, json={**edit, "baseVersion": 1}
    )
    assert russian.status_code == 200


async def test_audience_and_position_belong_to_the_article_not_to_a_translation(
    app: FastAPI, client: httpx.AsyncClient, editor: Headers, auth: Headers, library: None
) -> None:
    moved = await client.put(
        f"{API}/help/hub/en",
        headers=editor,
        json={
            "title": "Hub",
            "body": "For teachers now.",
            "audience": "teacher",
            "position": 9,
            "baseVersion": 1,
        },
    )
    assert moved.status_code == 200
    database: Database = app.state.db
    async with database.session_factory() as session:
        rows = list(await session.scalars(select(HelpArticle).where(HelpArticle.slug == "hub")))
    assert {(row.locale, row.audience, row.position) for row in rows} == {
        ("en", "teacher", 9),
        ("ru", "teacher", 9),
    }
    # The Russian text was not touched, only where the article stands.
    assert {row.locale: row.version for row in rows} == {"en": 2, "ru": 1}
    assert (await client.get(f"{API}/help/hub", headers=auth)).status_code == 404


async def test_an_editor_removes_a_translation_or_the_whole_article(
    client: httpx.AsyncClient, editor: Headers, library: None
) -> None:
    assert (await client.delete(f"{API}/help/hub/ru", headers=editor)).status_code == 204
    assert (await client.get(f"{API}/help/hub", headers=editor)).json()["locales"] == ["en"]
    assert (await client.delete(f"{API}/help/hub/ru", headers=editor)).status_code == 404
    # An edit that started before the translation was removed does not bring it back.
    gone = await client.put(
        f"{API}/help/hub/ru",
        headers=editor,
        json={"title": "x", "body": "x", "audience": "student", "baseVersion": 1},
    )
    assert gone.status_code == 409

    assert (await client.delete(f"{API}/help/studio", headers=editor)).status_code == 204
    assert (await client.get(f"{API}/help/studio", headers=editor)).status_code == 404
    assert (await client.delete(f"{API}/help/studio", headers=editor)).status_code == 404


async def test_an_editor_puts_articles_in_order(
    client: httpx.AsyncClient, editor: Headers, auth: Headers, library: None
) -> None:
    ordered = await client.put(
        f"{API}/help/order", headers=editor, json={"slugs": ["tests", "hub"]}
    )
    assert ordered.status_code == 204
    index = (await client.get(f"{API}/help", headers=auth)).json()
    assert [item["slug"] for item in index["articles"]] == ["tests", "hub"]


@pytest.mark.parametrize(
    "change",
    [
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 201},
        {"body": ""},
        {"body": "x" * 50_001},
        {"audience": "admin"},
        {"position": -1},
        {"colour": "red"},
    ],
)
async def test_a_malformed_article_is_refused(
    change: dict[str, Any], client: httpx.AsyncClient, editor: Headers
) -> None:
    refused = await client.put(f"{API}/help/new/en", headers=editor, json={**NEW, **change})
    assert refused.status_code == 422
    assert (await client.get(f"{API}/help/new", headers=editor)).status_code == 404


@pytest.mark.parametrize("path", ["Bad_Slug/en", "ok/english", "ok/EN", "-ok/en", "a--b/en"])
async def test_a_malformed_address_is_refused(
    path: str, client: httpx.AsyncClient, editor: Headers
) -> None:
    assert (await client.put(f"{API}/help/{path}", headers=editor, json=NEW)).status_code == 422


# ------------------------------------------------------------------ who may edit


async def test_only_the_attribute_lets_one_edit(
    app: FastAPI,
    client: httpx.AsyncClient,
    auth: Headers,
    teacher: Headers,
    author: Headers,
    library: None,
) -> None:
    plain = await admin(app, "plain@example.com")
    moderator = await admin(app, "moderator@example.com", MODERATE_CONTENT)
    edit = {"title": "x", "body": "x", "audience": "student", "baseVersion": 1}
    for who in (auth, teacher, author, plain, moderator):
        for response in (
            await client.put(f"{API}/help/hub/en", headers=who, json=edit),
            await client.put(f"{API}/help/brand-new/en", headers=who, json=NEW),
            await client.delete(f"{API}/help/hub", headers=who),
            await client.delete(f"{API}/help/hub/ru", headers=who),
            await client.put(f"{API}/help/order", headers=who, json={"slugs": ["tests", "hub"]}),
        ):
            assert response.status_code == 403
            assert response.json()["error"]["code"] == "permission_required"
        assert (await client.get(f"{API}/help", headers=who)).json()["canEdit"] is False
    # Nothing was changed by any of them.
    assert (await client.get(f"{API}/help/hub", headers=auth)).json()["version"] == 1
    # An admin who is not a teacher and holds no such attribute reads as a student does.
    assert (await client.get(f"{API}/help/studio", headers=plain)).status_code == 404


async def test_root_edits_without_being_given_the_attribute(
    client: httpx.AsyncClient, root: Headers, library: None
) -> None:
    index = (await client.get(f"{API}/help", headers=root)).json()
    assert index["canEdit"] is True and len(index["articles"]) == 3
    saved = await client.put(f"{API}/help/by-root/en", headers=root, json=NEW)
    assert saved.status_code == 200


async def test_an_article_remembers_who_changed_it_and_survives_them(
    app: FastAPI, client: httpx.AsyncClient, editor: Headers
) -> None:
    await client.put(f"{API}/help/sharing/en", headers=editor, json=NEW)
    me = (await client.get(f"{API}/users/me", headers=editor)).json()["id"]
    database: Database = app.state.db
    async with database.session_factory() as session, session.begin():
        row = await session.get(HelpArticle, ("sharing", "en"))
        assert row is not None and row.updated_by == uuid.UUID(me)
        user = await session.get(User, uuid.UUID(me))
        await session.delete(user)
    async with database.session_factory() as session:
        row = await session.get(HelpArticle, ("sharing", "en"))
        assert row is not None and row.updated_by is None


async def test_the_database_knows_two_audiences(app: FastAPI, client: httpx.AsyncClient) -> None:
    database: Database = app.state.db
    async with database.session_factory() as session:
        session.add(HelpArticle(slug="x", locale="en", audience="everyone", title="x", body="x"))
        with pytest.raises(IntegrityError, match="known_audience"):
            await session.commit()


# ------------------------------------------------------------------------- seeding


async def test_seeding_adds_what_is_missing_and_touches_nothing_else(
    app: FastAPI, client: httpx.AsyncClient, editor: Headers, auth: Headers
) -> None:
    assert await seed(app, article("hub", "en"), article("hub", "ru")) == 2
    assert await seed(app, article("hub", "en"), article("hub", "ru")) == 0  # a second replica

    # An editor changes one article and moves it...
    await client.put(
        f"{API}/help/hub/en",
        headers=editor,
        json={
            "title": "Edited",
            "body": "Edited.",
            "audience": "student",
            "position": 5,
            "baseVersion": 1,
        },
    )
    # ...and the next release ships that article reworded, a new translation, a new article.
    added = await seed(
        app,
        article("hub", "en", title="From the release", position=1),
        article("hub", "zh", position=1),
        article("tests", "en", position=2),
    )
    assert added == 2
    edited = (await client.get(f"{API}/help/hub", headers=auth)).json()
    assert (edited["title"], edited["version"], edited["locales"]) == (
        "Edited",
        2,
        ["en", "ru", "zh"],
    )
    # The new translation stands where the editor put the article, not where the file says.
    chinese = (await client.get(f"{API}/help/hub", headers=auth, params={"lang": "zh"})).json()
    assert chinese["position"] == 5
    assert await seed(app) == 0


async def test_an_article_deleted_by_an_editor_comes_back_only_from_the_release(
    app: FastAPI, client: httpx.AsyncClient, editor: Headers
) -> None:
    # Known and documented: a deleted article that the release still ships is seeded again.
    await seed(app, article("hub", "en"))
    await client.delete(f"{API}/help/hub", headers=editor)
    assert await seed(app, article("hub", "en")) == 1


async def test_the_release_ships_every_article_in_every_language(settings: Settings) -> None:
    articles = read_help_files(settings.content_dir / "help")
    by_slug: dict[str, set[str]] = {}
    for item in articles:
        by_slug.setdefault(item.slug, set()).add(item.locale)
        assert item.title and item.body.strip() and not item.body.startswith("# ")
        assert len(item.body) < 50_000
    assert by_slug and all(locales == {"en", "ru", "zh"} for locales in by_slug.values())
    assert {item.audience for item in articles} == {"student", "teacher"}
    # Within an audience the order is unambiguous.
    places = [(item.audience, item.position) for item in articles if item.locale == "en"]
    assert len(places) == len(set(places))


async def test_the_application_starts_with_the_articles_of_the_release(
    app: FastAPI, client: httpx.AsyncClient, settings: Settings, auth: Headers, teacher: Headers
) -> None:
    articles = read_help_files(settings.content_dir / "help")
    assert await seed(app, *articles) == len(articles)
    mine = (await client.get(f"{API}/help", headers=auth, params={"lang": "ru"})).json()
    assert mine["articles"][0] == {
        "slug": "getting-started",
        "audience": "student",
        "position": 1,
        "title": "С чего начать",
        "locale": "ru",
    }
    assert all(item["audience"] == "student" for item in mine["articles"])
    both = (await client.get(f"{API}/help", headers=teacher)).json()
    assert {item["audience"] for item in both["articles"]} == {"student", "teacher"}
    first = (await client.get(f"{API}/help/getting-started", headers=auth)).json()
    assert first["title"] == "Getting started" and "**hub**" in first["body"]


def test_an_article_file_is_a_title_and_a_text() -> None:
    assert parse_article("# The hub\n\nFirst.\n\nSecond.\n\n", "x") == (
        "The hub",
        "First.\n\nSecond.\n",
    )
    assert parse_article("﻿# With a BOM\ntext", "x") == ("With a BOM", "text\n")
    for bad in (
        "No heading\n\ntext",
        "#  \n\ntext",
        "## Second level\n\ntext",
        "# Only a title\n\n",
    ):
        with pytest.raises(HelpFileError):
            parse_article(bad, "x")


def test_help_files_are_found_by_their_place(tmp_path: Path) -> None:
    assert read_help_files(tmp_path) == []  # an installation without any
    folder = tmp_path / "teacher" / "03-sharing-things"
    folder.mkdir(parents=True)
    (folder / "en.md").write_text("# Sharing\n\nText.\n", "utf-8")
    assert read_help_files(tmp_path) == [
        SeedArticle("sharing-things", "en", "teacher", 3, "Sharing", "Text.\n")
    ]

    (folder / "notes.txt").write_text("stray", "utf-8")
    with pytest.raises(HelpFileError, match=r"notes\.txt: name the file"):
        read_help_files(tmp_path)
    (folder / "notes.txt").unlink()

    (tmp_path / "student" / "sharing-things").mkdir(parents=True)
    with pytest.raises(HelpFileError, match="name the directory"):
        read_help_files(tmp_path)
    (tmp_path / "student" / "sharing-things").rename(tmp_path / "student" / "01-sharing-things")
    with pytest.raises(HelpFileError, match="already used by help/student/01-sharing-things"):
        read_help_files(tmp_path)
