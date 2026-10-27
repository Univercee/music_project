"""A release ships several official courses: `content/` and `content/courses/*`."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.auth.models import OFFICIAL_USER_ID
from app.content.catalog_store import PRIVATE, PUBLIC, CourseRow, get_course
from app.content.repository import (
    ContentBundle,
    FsContentRepository,
    course_directories,
    fs_documents,
    load_bundle,
)
from app.content.seed import official_course_id, seed_content
from app.content.validation import build_manifest, check_manifest, validate_bundle
from app.core.config import Settings
from app.core.db import Database
from scripts.content_sync import import_content, write_files
from tests.conftest import COURSE, OFFICIAL_HANDLE
from tests.content.test_store import wipe_content


def release_courses(settings: Settings) -> list[Path]:
    return course_directories(settings.content_dir)


# ------------------------------------------------------------------ the layout


def test_the_content_directory_comes_first_then_the_courses_by_name(tmp_path: Path) -> None:
    assert course_directories(tmp_path) == [tmp_path]  # no `courses/` at all
    for name in ("b", "a"):
        (tmp_path / "courses" / name).mkdir(parents=True)
    (tmp_path / "courses" / "README.md").write_text("not a course", "utf-8")
    assert course_directories(tmp_path) == [
        tmp_path,
        tmp_path / "courses/a",
        tmp_path / "courses/b",
    ]


def test_the_release_ships_the_official_courses(settings: Settings) -> None:
    ids = [load_bundle(fs_documents(path)).course.id for path in release_courses(settings)]
    assert ids[0] == "solfeggio-basics"
    assert len(ids) == len(set(ids)) > 1
    # A course lies in a directory of its name.
    assert ids[1:] == [path.name for path in release_courses(settings)[1:]]


def test_every_course_of_the_release_can_be_released(settings: Settings) -> None:
    for path in release_courses(settings):
        bundle = FsContentRepository(path).load()
        assert validate_bundle(bundle) == [], path.name
        lock = json.loads((path / "manifest.lock.json").read_text("utf-8"))
        assert check_manifest(build_manifest(bundle), lock) == [], path.name


def test_courses_share_the_glossaries_of_the_content_directory(settings: Settings) -> None:
    first, *others = (FsContentRepository(path).load() for path in release_courses(settings))
    for bundle in others:
        assert bundle.glossaries == first.glossaries


def test_every_schema_a_document_names_exists(settings: Settings) -> None:
    for path in release_courses(settings):
        for document in path.rglob("*.json"):
            reference = json.loads(document.read_text("utf-8")).get("$schema")
            if reference:
                assert (document.parent / reference).is_file(), f"{document}: {reference}"


def test_a_course_under_courses_is_exported_without_the_glossaries(
    tmp_path: Path, bundle: ContentBundle
) -> None:
    root = tmp_path / "courses" / "x"
    # As the database holds them: the files' own `$schema` lines are not part of a document.
    documents = {
        path: {k: v for k, v in body.items() if k != "$schema"}
        for path, body in bundle.documents.items()
    }
    written = write_files(documents, root)
    assert written == len(bundle.documents) - 3 and not (root / "glossary").exists()
    assert json.loads((root / "course.json").read_text("utf-8"))["$schema"] == (
        "../../schemas/course.schema.json"
    )
    topic = json.loads((root / "topics/notation-basics/topic.json").read_text("utf-8"))
    assert topic["$schema"] == "../../../../schemas/topic.schema.json"


# ------------------------------------------------------------------ the database


@pytest.mark.db
async def test_a_new_installation_gets_every_course_and_publishes_the_official_one(
    app: FastAPI, client: httpx.AsyncClient, settings: Settings
) -> None:
    database: Database = app.state.db
    await wipe_content(database)
    first, *more = (load_bundle(fs_documents(p)).documents for p in release_courses(settings))
    assert await seed_content(database.session_factory, first, OFFICIAL_USER_ID, more) == COURSE

    async with database.session_factory() as session:
        courses = {c.id: c for c in await session.scalars(select(CourseRow))}
        # Whatever else the release ships, the first course is the official one.
        assert await official_course_id(session, OFFICIAL_USER_ID) == COURSE
    assert set(courses) == {
        f"{OFFICIAL_HANDLE}/{documents['course.json']['id']}" for documents in (first, *more)
    }
    assert courses[COURSE].visibility == PUBLIC
    # The other courses wait for their authors to publish them in the studio.
    assert {c.visibility for c in courses.values() if c.id != COURSE} == {PRIVATE}


@pytest.mark.db
async def test_an_installation_with_a_course_is_not_given_the_others(
    app: FastAPI, client: httpx.AsyncClient, settings: Settings
) -> None:
    database: Database = app.state.db
    first, *more = (load_bundle(fs_documents(p)).documents for p in release_courses(settings))
    await seed_content(database.session_factory, first, OFFICIAL_USER_ID, more)
    async with database.session_factory() as session:
        assert list(await session.scalars(select(CourseRow.id))) == [COURSE]


@pytest.mark.db
async def test_a_course_directory_is_imported_on_its_own(
    app: FastAPI, client: httpx.AsyncClient, settings: Settings
) -> None:
    database: Database = app.state.db
    extra = release_courses(settings)[1]
    address = f"{OFFICIAL_HANDLE}/{extra.name}"
    documents, warnings = await import_content(settings, extra)
    assert documents > 0 and warnings == []
    async with database.session_factory() as session:
        course = await get_course(session, address)
        assert course is not None and course.owner_id == OFFICIAL_USER_ID
        # The official course is still the first one, and the glossaries are the shared ones.
        assert await official_course_id(session, OFFICIAL_USER_ID) == COURSE
