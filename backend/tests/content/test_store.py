"""Content in the database: seeding, replacing, and the round trip to files."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text

from app.content.provider import ContentProvider
from app.content.repository import (
    ContentBundle,
    ContentError,
    FsContentRepository,
    MemoryDocuments,
    content_version,
    load_bundle,
)
from app.content.store import (
    current_revision,
    lock_for_write,
    read_documents,
    replace_documents,
    seed_if_empty,
    write_documents,
)
from app.core.config import Settings
from app.core.db import Database
from scripts.content_sync import export_content, import_content, write_files

pytestmark = pytest.mark.db

LESSON = "topics/notation-basics/lessons/notes-on-the-staff"


async def wipe_content(database: Database) -> None:
    async with database.engine.begin() as connection:
        await connection.execute(text("TRUNCATE content_documents, content_meta"))


async def stored(database: Database) -> tuple[int | None, dict[str, object]]:
    async with database.session_factory() as session:
        return await current_revision(session), await read_documents(session)


async def test_seeding_stores_exactly_the_documents_of_the_course(
    app: FastAPI, client: httpx.AsyncClient, bundle: ContentBundle
) -> None:
    revision, documents = await stored(app.state.db)
    assert revision == 1
    assert documents == bundle.documents
    # Generated or auxiliary files are not content.
    assert not any("schemas/" in path or "manifest" in path for path in documents)
    # What the application serves is what the directory holds.
    assert (await app.state.content.get()).version == bundle.version


async def test_seeding_happens_once(
    app: FastAPI, client: httpx.AsyncClient, bundle: ContentBundle
) -> None:
    database: Database = app.state.db
    changed = {**bundle.documents, "course.json": {"id": "something-else"}}
    assert await seed_if_empty(database.session_factory, changed) is False
    assert (await stored(database))[1] == bundle.documents


async def test_replicas_starting_together_seed_once(
    app: FastAPI, client: httpx.AsyncClient, bundle: ContentBundle
) -> None:
    database: Database = app.state.db
    await wipe_content(database)
    results = await asyncio.gather(
        *(seed_if_empty(database.session_factory, bundle.documents) for _ in range(5))
    )
    assert sorted(results) == [False, False, False, False, True]
    assert (await stored(database)) == (1, bundle.documents)


async def test_unseeded_content_is_reported_not_served(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    database: Database = app.state.db
    await wipe_content(database)
    with pytest.raises(RuntimeError, match="not been seeded"):
        await ContentProvider(database, refresh_seconds=0).get()
    async with database.session_factory() as session:
        with pytest.raises(RuntimeError, match="not been seeded"):
            await lock_for_write(session)


async def test_writes_bump_the_revision_and_can_delete(
    app: FastAPI, client: httpx.AsyncClient, bundle: ContentBundle
) -> None:
    database: Database = app.state.db
    async with database.session_factory() as session, session.begin():
        assert await lock_for_write(session) == 1
        await write_documents(
            session, {"extra.json": {"a": 1}, "i18n/en.json": {"title": "X"}}, None
        )
    revision, documents = await stored(database)
    assert revision == 2
    assert documents["extra.json"] == {"a": 1} and documents["i18n/en.json"] == {"title": "X"}

    async with database.session_factory() as session, session.begin():
        await replace_documents(session, bundle.documents)
    assert await stored(database) == (3, bundle.documents)


async def test_documents_keep_the_key_order_they_were_written_with(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    database: Database = app.state.db
    body = {"zeta": 1, "alpha": 2, "mid": {"y": 1, "b": 2}}
    async with database.session_factory() as session, session.begin():
        await write_documents(session, {"order.json": body}, None)
    saved = (await stored(database))[1]["order.json"]
    assert json.dumps(saved) == json.dumps(body)  # an export diffs cleanly against the original


# ------------------------------------------------------------------ files <-> database


def test_version_ignores_key_order_but_not_content() -> None:
    assert content_version({"a.json": {"x": 1, "y": 2}}) == content_version(
        {"a.json": {"y": 2, "x": 1}}
    )
    assert content_version({"a.json": {"x": 1}}) != content_version({"a.json": {"x": 2}})
    assert content_version({"a.json": {"x": 1}}) != content_version({"b.json": {"x": 1}})


def test_exported_files_point_editors_at_their_schema(
    tmp_path: Path, bundle: ContentBundle
) -> None:
    assert write_files(bundle.documents, tmp_path) == len(bundle.documents)
    refs = {
        "course.json": "./schemas/course.schema.json",
        "glossary/ru.json": "../schemas/glossary.schema.json",
        "topics/notation-basics/topic.json": "../../schemas/topic.schema.json",
        f"{LESSON}/lesson.json": "../../../../schemas/lesson.schema.json",
    }
    for path, ref in refs.items():
        assert json.loads((tmp_path / path).read_text("utf-8"))["$schema"] == ref
    translations = json.loads((tmp_path / LESSON / "i18n/zh.json").read_text("utf-8"))
    assert "$schema" not in translations and translations["title"] == "五线谱上的音符"
    # Written as readable UTF-8, not escapes.
    assert "五线谱" in (tmp_path / LESSON / "i18n/zh.json").read_text("utf-8")


async def test_export_then_import_round_trips_an_edit(
    app: FastAPI,
    client: httpx.AsyncClient,
    settings: Settings,
    bundle: ContentBundle,
    tmp_path: Path,
) -> None:
    database: Database = app.state.db
    # An edit made in the running application...
    edited = {**bundle.documents[f"{LESSON}/i18n/ru.json"], "title": "Изменённый урок"}
    async with database.session_factory() as session, session.begin():
        await write_documents(session, {f"{LESSON}/i18n/ru.json": edited}, None)

    # ...is written to files, which load and validate like the repository's own content...
    assert await export_content(settings, tmp_path) == len(bundle.documents)
    exported = FsContentRepository(tmp_path).load()
    assert exported.messages["lesson:notes-on-the-staff"]["ru"]["title"] == "Изменённый урок"

    # ...and files changed by hand go back into the database.
    path = tmp_path / LESSON / "i18n/ru.json"
    path.write_text(path.read_text("utf-8").replace("Изменённый урок", "Урок из файла"), "utf-8")
    assert await import_content(settings, tmp_path) == (len(bundle.documents), [])
    served = await app.state.content.get()
    assert served.lesson_out("notes-on-the-staff", "ru").title == "Урок из файла"


def _without_title(root: Path, locale: str) -> None:
    path = root / LESSON / f"i18n/{locale}.json"
    translations = json.loads(path.read_text("utf-8"))
    del translations["title"]
    path.write_text(json.dumps(translations, ensure_ascii=False), "utf-8")


async def test_import_takes_what_the_editor_would_have_saved(
    app: FastAPI,
    client: httpx.AsyncClient,
    settings: Settings,
    bundle: ContentBundle,
    tmp_path: Path,
) -> None:
    # An unfinished translation is how the editor's work in progress looks when
    # exported: it has to come back in, with the gap pointed out.
    write_files(bundle.documents, tmp_path)
    _without_title(tmp_path, "zh")

    count, warnings = await import_content(settings, tmp_path)
    assert count == len(bundle.documents)
    assert warnings == ["lesson:notes-on-the-staff [zh]: missing translation for 'title'"]
    served = await app.state.content.get()
    assert served.lesson_out("notes-on-the-staff", "zh").title == "Notes on the staff"


async def test_import_refuses_content_that_does_not_validate(
    app: FastAPI,
    client: httpx.AsyncClient,
    settings: Settings,
    bundle: ContentBundle,
    tmp_path: Path,
) -> None:
    write_files(bundle.documents, tmp_path)
    _without_title(tmp_path, "en")  # the course's default language

    with pytest.raises(ContentError) as failure:
        await import_content(settings, tmp_path)
    assert any("missing translation for 'title'" in problem for problem in failure.value.problems)
    assert (await stored(app.state.db)) == (1, bundle.documents)  # untouched


def test_a_missing_document_is_named(bundle: ContentBundle) -> None:
    documents = dict(bundle.documents)
    del documents[f"{LESSON}/i18n/zh.json"]
    with pytest.raises(ContentError, match=r"i18n/zh\.json: document is missing"):
        load_bundle(MemoryDocuments(documents))
