"""Content in the database: seeding, rows and documents, loaded copies, the round trip to files."""

from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, text

from app.auth.models import OFFICIAL_USER_ID
from app.content.catalog_store import (
    PUBLIC,
    CourseRow,
    LessonRow,
    TopicRow,
    course_documents,
    create_course,
    get_course,
    read_course_documents,
    replace_course,
    split_documents,
    write_course_documents,
)
from app.content.provider import ContentCache, GlossaryProvider, parse_glossaries
from app.content.reader import ContentReader
from app.content.repository import (
    ContentBundle,
    ContentError,
    Documents,
    FsContentRepository,
    MemoryDocuments,
    content_version,
    load_bundle,
)
from app.content.seed import seed_content
from app.content.service import CourseContent
from app.content.store import (
    current_revision,
    glossary_documents,
    read_glossaries,
    write_glossaries,
)
from app.core.config import Settings
from app.core.db import Database
from scripts.content_sync import export_content, import_content, write_files
from tests.conftest import COURSE, OFFICIAL_HANDLE

pytestmark = pytest.mark.db

# As the documents of the course name them, and as the rows do: by address.
COURSE_SLUG = "solfeggio-basics"
TOPIC = "notation-basics"
LESSON_ID = "notes-on-the-staff"
LESSON = f"topics/{TOPIC}/lessons/{LESSON_ID}"
TOPIC_ADDRESS = f"{COURSE}/{TOPIC}"
LESSON_ADDRESS = f"{COURSE}/{LESSON_ID}"


def course_only(documents: Documents) -> Documents:
    return {path: body for path, body in documents.items() if not path.startswith("glossary/")}


async def wipe_content(database: Database) -> None:
    async with database.engine.begin() as connection:
        await connection.execute(
            text("TRUNCATE content_documents, content_meta, lessons, topics, courses CASCADE")
        )


async def stored_course(database: Database, course_id: str = COURSE) -> tuple[int, Documents]:
    """The version of a stored course and its documents."""
    async with database.session_factory() as session:
        course = await get_course(session, course_id)
        assert course is not None
        return course.version, await read_course_documents(session, course)


async def served(app: FastAPI) -> CourseContent:
    """The official course as a request would get it now."""
    database: Database = app.state.db
    async with database.session_factory() as session:
        reader = ContentReader(session, app.state.content_cache, app.state.glossaries)
        return await reader.course(await reader.course_root(COURSE))


# ---------------------------------------------------------------------------- seeding


async def test_seeding_stores_the_course_as_rows_and_the_glossaries_as_documents(
    app: FastAPI, client: httpx.AsyncClient, bundle: ContentBundle
) -> None:
    database: Database = app.state.db
    version, documents = await stored_course(database)
    assert version == 1
    assert documents == course_only(bundle.documents)
    async with database.session_factory() as session:
        assert await current_revision(session) == 1
        assert await read_glossaries(session) == glossary_documents(bundle.documents)
        course = await get_course(session, COURSE)
        assert course is not None
        # The official account is its author, and it is open to everyone.
        assert (course.owner_id, course.visibility) == (OFFICIAL_USER_ID, PUBLIC)
        topics = list(await session.scalars(select(TopicRow)))
        lessons = list(await session.scalars(select(LessonRow).order_by(LessonRow.id)))
    # A row is identified by its address; the documents go on using the last part.
    assert f"{OFFICIAL_HANDLE}/{COURSE_SLUG}" == COURSE
    assert {topic.id for topic in topics} == {f"{COURSE}/{slug}" for slug in bundle.topics}
    assert TOPIC_ADDRESS in {topic.id for topic in topics}
    assert [(lesson.id, lesson.course_id, lesson.topic_id) for lesson in lessons] == sorted(
        (f"{COURSE}/{slug}", COURSE, f"{COURSE}/{topic}")
        for slug, topic in bundle.lesson_topic.items()
    )
    assert {LESSON_ADDRESS, f"{COURSE}/rhythm-and-intervals"} <= {lesson.id for lesson in lessons}
    assert {lesson.body["id"] for lesson in lessons} == set(bundle.lessons)
    # What the application serves is what the directory holds.
    assert (await served(app)).version == bundle.version


async def test_seeding_happens_once(
    app: FastAPI, client: httpx.AsyncClient, bundle: ContentBundle
) -> None:
    database: Database = app.state.db
    changed = {**bundle.documents, "course.json": {**bundle.documents["course.json"], "id": "x"}}
    assert await seed_content(database.session_factory, changed, OFFICIAL_USER_ID) == COURSE
    assert await stored_course(database) == (1, course_only(bundle.documents))
    async with database.session_factory() as session:
        assert await current_revision(session) == 1
        assert list(await session.scalars(select(CourseRow.id))) == [COURSE]


async def test_replicas_starting_together_seed_once(
    app: FastAPI, client: httpx.AsyncClient, bundle: ContentBundle
) -> None:
    database: Database = app.state.db
    await wipe_content(database)
    results = await asyncio.gather(
        *(
            seed_content(database.session_factory, bundle.documents, OFFICIAL_USER_ID)
            for _ in range(5)
        )
    )
    assert results == [COURSE] * 5
    assert await stored_course(database) == (1, course_only(bundle.documents))
    async with database.session_factory() as session:
        assert await current_revision(session) == 1


async def test_unseeded_glossaries_are_reported_not_served(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    database: Database = app.state.db
    await wipe_content(database)
    with pytest.raises(RuntimeError, match="not been seeded"):
        await GlossaryProvider(database, refresh_seconds=0).get()


# ----------------------------------------------------------------- rows and documents


def test_documents_are_sorted_into_the_rows_they_belong_to(bundle: ContentBundle) -> None:
    split = split_documents(bundle.documents)
    assert split.course.body == bundle.documents["course.json"]
    assert split.course.texts is not None and set(split.course.texts) == {"en", "ru", "zh"}
    assert set(split.topics) == set(bundle.topics) >= {TOPIC}
    assert {key: topic for key, (topic, _) in split.lessons.items()} == bundle.lesson_topic
    assert split.lessons["rhythm-and-intervals"][0] == TOPIC
    lesson = split.lessons[LESSON_ID][1]
    assert lesson.body == bundle.documents[f"{LESSON}/lesson.json"]
    assert lesson.texts is not None
    assert lesson.texts["zh"] == bundle.documents[f"{LESSON}/i18n/zh.json"]
    # Glossaries are not part of any course.
    assert "glossary/en.json" in bundle.documents


async def test_a_change_touches_its_row_and_bumps_the_course(
    app: FastAPI, client: httpx.AsyncClient, bundle: ContentBundle
) -> None:
    database: Database = app.state.db
    edited = {**bundle.documents[f"{LESSON}/i18n/ru.json"], "title": "Изменённый урок"}
    async with database.session_factory() as session, session.begin():
        course = await get_course(session, COURSE, lock=True)
        assert course is not None
        await write_course_documents(session, course, {f"{LESSON}/i18n/ru.json": edited}, None)

    version, documents = await stored_course(database)
    assert version == 2
    assert documents[f"{LESSON}/i18n/ru.json"]["title"] == "Изменённый урок"
    # Everything else is as it was, other languages of the same lesson included.
    untouched = {path: body for path, body in documents.items() if path != f"{LESSON}/i18n/ru.json"}
    assert untouched.items() <= course_only(bundle.documents).items()
    async with database.session_factory() as session:
        lesson = await session.get(LessonRow, LESSON_ADDRESS)
        assert lesson is not None
        # What lists and search show is kept in step with the texts.
        assert lesson.summary["title"]["ru"] == "Изменённый урок"
        assert "изменённый урок" in lesson.search_text


async def test_documents_keep_the_key_order_they_were_written_with(
    app: FastAPI, client: httpx.AsyncClient, bundle: ContentBundle
) -> None:
    database: Database = app.state.db
    body = {"id": TOPIC, "zeta": 1, "alpha": 2, "mid": {"y": 1, "b": 2}}
    async with database.session_factory() as session, session.begin():
        course = await get_course(session, COURSE, lock=True)
        assert course is not None
        await write_course_documents(session, course, {f"topics/{TOPIC}/topic.json": body}, None)
    saved = (await stored_course(database))[1][f"topics/{TOPIC}/topic.json"]
    assert json.dumps(saved) == json.dumps(body)  # an export diffs cleanly against the original


async def test_the_summary_counts_what_learners_are_shown(
    app: FastAPI, client: httpx.AsyncClient, bundle: ContentBundle
) -> None:
    database: Database = app.state.db
    async with database.session_factory() as session:
        course = await get_course(session, COURSE)
        assert course is not None
        assert course.summary == {
            "title": {
                "en": "Solfeggio: the basics",
                "ru": "Сольфеджио: основы",
                "zh": bundle.messages["course"]["zh"]["title"],
            },
            "locales": ["en", "ru", "zh"],
            "defaultLocale": "en",
            "topicCount": len(bundle.topics),
            "lessonCount": len(bundle.lessons),
        }
    hidden = {**bundle.documents[f"{LESSON}/lesson.json"], "retired": True}
    async with database.session_factory() as session, session.begin():
        course = await get_course(session, COURSE, lock=True)
        assert course is not None
        await write_course_documents(session, course, {f"{LESSON}/lesson.json": hidden}, None)
        assert course.summary["lessonCount"] == len(bundle.lessons) - 1


async def test_two_courses_can_name_a_lesson_alike_and_stay_apart(
    app: FastAPI, client: httpx.AsyncClient, bundle: ContentBundle
) -> None:
    """Names are a course's own. They used to be shared by every course, so that one
    author could not use a name another had taken, and learned of it by trying."""
    database: Database = app.state.db
    another = f"{OFFICIAL_HANDLE}/another-course"
    other: dict[str, Any] = {
        "course.json": {**bundle.documents["course.json"], "id": "another-course"},
        **{
            path: body
            for path, body in course_only(bundle.documents).items()
            if path != "course.json"
        },
    }
    async with database.session_factory() as session:
        await create_course(session, other, OFFICIAL_USER_ID, course_id=another)
        await session.commit()

    # The same names, in two courses: two sets of rows.
    async with database.session_factory() as session:
        ids = set(await session.scalars(select(LessonRow.id)))
    assert {LESSON_ADDRESS, f"{another}/{LESSON_ID}"} <= ids
    assert len(ids) == 2 * len(bundle.lessons)

    # Writing to one does not reach the other.
    edited = {**bundle.documents[f"{LESSON}/i18n/en.json"], "title": "Edited"}
    async with database.session_factory() as session:
        course = await get_course(session, another, lock=True)
        assert course is not None
        await write_course_documents(session, course, {f"{LESSON}/i18n/en.json": edited}, None)
        await session.commit()
    assert (await stored_course(database))[1] == course_only(bundle.documents)
    assert (await stored_course(database, another))[1][f"{LESSON}/i18n/en.json"] == edited


async def test_replacing_a_course_drops_what_the_documents_no_longer_mention(
    app: FastAPI, client: httpx.AsyncClient, bundle: ContentBundle
) -> None:
    database: Database = app.state.db
    smaller = course_only(bundle.documents)
    second = f"topics/{TOPIC}/lessons/rhythm-and-intervals/"
    smaller = {path: body for path, body in smaller.items() if not path.startswith(second)}
    topic = smaller[f"topics/{TOPIC}/topic.json"]
    smaller[f"topics/{TOPIC}/topic.json"] = {**topic, "lessons": [LESSON_ID]}
    async with database.session_factory() as session, session.begin():
        course = await get_course(session, COURSE, lock=True)
        assert course is not None
        await replace_course(session, course, smaller, None)
    version, documents = await stored_course(database)
    assert (version, documents) == (2, smaller)


def test_rows_become_the_documents_of_a_content_directory(bundle: ContentBundle) -> None:
    course = CourseRow(id="c", owner_id=uuid.uuid4(), body={"id": "c"}, texts={"en": {"a": "A"}})
    topic = TopicRow(id="t", course_id="c", body={"id": "t"}, texts={"en": {"b": "B"}})
    lesson = LessonRow(
        id="l",
        owner_id=course.owner_id,
        course_id="c",
        topic_id="t",
        body={"id": "l"},
        texts={"en": {"c": "C"}, "ru": {"c": "Ц"}},
    )
    assert course_documents(course, [topic], [lesson]) == {
        "course.json": {"id": "c"},
        "i18n/en.json": {"a": "A"},
        "topics/t/topic.json": {"id": "t"},
        "topics/t/i18n/en.json": {"b": "B"},
        "topics/t/lessons/l/lesson.json": {"id": "l"},
        "topics/t/lessons/l/i18n/en.json": {"c": "C"},
        "topics/t/lessons/l/i18n/ru.json": {"c": "Ц"},
    }


# ----------------------------------------------------------------------- loaded copies


async def test_a_loaded_course_is_reused_until_it_changes(
    app: FastAPI, client: httpx.AsyncClient, bundle: ContentBundle
) -> None:
    database: Database = app.state.db
    first = await served(app)
    assert await served(app) is first  # nothing changed: no reload

    edited = {**bundle.documents[f"{LESSON}/i18n/en.json"], "title": "Edited"}
    async with database.session_factory() as session, session.begin():
        course = await get_course(session, COURSE, lock=True)
        assert course is not None
        await write_course_documents(session, course, {f"{LESSON}/i18n/en.json": edited}, None)

    second = await served(app)
    assert second is not first
    assert second.lesson_out(LESSON_ADDRESS, "en").title == "Edited"
    assert second.version != first.version


async def test_another_process_sees_an_edit_on_its_very_next_request(
    app: FastAPI, client: httpx.AsyncClient, bundle: ContentBundle
) -> None:
    database: Database = app.state.db
    elsewhere = ContentCache()  # the loaded copies of another replica

    async def title() -> str:
        async with database.session_factory() as session:
            reader = ContentReader(session, elsewhere, app.state.glossaries)
            content = await reader.course(await reader.course_root(COURSE))
            return content.lesson_out(LESSON_ADDRESS, "en").title

    assert await title() == "Notes on the staff"
    edited = {**bundle.documents[f"{LESSON}/i18n/en.json"], "title": "Edited elsewhere"}
    async with database.session_factory() as session, session.begin():
        course = await get_course(session, COURSE, lock=True)
        assert course is not None
        await write_course_documents(session, course, {f"{LESSON}/i18n/en.json": edited}, None)
    assert await title() == "Edited elsewhere"
    assert len(elsewhere) == 1


def test_the_cache_keeps_the_most_recently_used() -> None:
    cache = ContentCache(capacity=2)
    cache.put("course", "a", (1, 1), "A")
    cache.put("course", "b", (1, 1), "B")
    assert cache.get("course", "a", (1, 1)) == "A"  # used: "b" is now the oldest
    cache.put("course", "c", (1, 1), "C")
    assert cache.get("course", "b", (1, 1)) is None
    assert cache.get("course", "a", (1, 1)) == "A" and cache.get("course", "c", (1, 1)) == "C"
    # A copy loaded from another version is not the copy asked for.
    assert cache.get("course", "a", (2, 1)) is None
    assert cache.get("course", "a", (1, 2)) is None  # the glossaries changed
    # A course and a lesson may share an id without sharing a copy.
    assert cache.get("lesson", "a", (1, 1)) is None


async def test_a_change_to_the_glossaries_reloads_what_was_built_with_them(
    app: FastAPI, client: httpx.AsyncClient, bundle: ContentBundle
) -> None:
    database: Database = app.state.db
    before = await served(app)
    glossaries = glossary_documents(bundle.documents)
    russian = glossaries["glossary/ru.json"]
    renamed = {**russian, "intervals": {**russian["intervals"], "M3": {"name": "терция большая"}}}
    async with database.session_factory() as session, session.begin():
        await write_glossaries(session, {**glossaries, "glossary/ru.json": renamed})
    await app.state.glossaries.refresh()

    after = await served(app)
    assert after is not before
    assert after.glossaries["ru"].intervals["M3"].name == "терция большая"


def test_glossaries_are_parsed_per_language(bundle: ContentBundle) -> None:
    glossaries = parse_glossaries(7, glossary_documents(bundle.documents))
    assert glossaries.revision == 7 and glossaries.locales == ("en", "ru", "zh")
    assert glossaries.by_locale["ru"].default_naming == "solfege"
    with pytest.raises(ContentError, match=r"glossary/xx\.json"):
        parse_glossaries(1, {"glossary/xx.json": {"defaultNaming": "letters"}})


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
        course = await get_course(session, COURSE, lock=True)
        assert course is not None
        await write_course_documents(session, course, {f"{LESSON}/i18n/ru.json": edited}, None)

    # ...is written to files, which load and validate like the repository's own content...
    assert await export_content(settings, tmp_path) == len(bundle.documents)
    exported = FsContentRepository(tmp_path).load()
    assert exported.messages["lesson:notes-on-the-staff"]["ru"]["title"] == "Изменённый урок"

    # ...and files changed by hand go back into the database.
    path = tmp_path / LESSON / "i18n/ru.json"
    path.write_text(path.read_text("utf-8").replace("Изменённый урок", "Урок из файла"), "utf-8")
    assert await import_content(settings, tmp_path) == (len(bundle.documents), [])
    assert (await served(app)).lesson_out(LESSON_ADDRESS, "ru").title == "Урок из файла"


async def test_export_names_the_course_or_takes_the_official_one(
    app: FastAPI, client: httpx.AsyncClient, settings: Settings, tmp_path: Path
) -> None:
    assert await export_content(settings, tmp_path / "a", COURSE) > 0
    # The files name the course as its documents do; whose it is is not in them.
    assert json.loads((tmp_path / "a" / "course.json").read_text("utf-8"))["id"] == COURSE_SLUG
    with pytest.raises(ContentError, match="no course 'nope'"):
        await export_content(settings, tmp_path / "b", "nope")


async def test_import_into_an_empty_catalog_creates_the_official_course(
    app: FastAPI,
    client: httpx.AsyncClient,
    settings: Settings,
    bundle: ContentBundle,
    tmp_path: Path,
) -> None:
    database: Database = app.state.db
    await wipe_content(database)
    write_files(bundle.documents, tmp_path)
    assert (await import_content(settings, tmp_path))[0] == len(bundle.documents)
    async with database.session_factory() as session:
        course = await get_course(session, COURSE)
        assert course is not None
        assert (course.owner_id, course.visibility) == (OFFICIAL_USER_ID, PUBLIC)
        assert await read_glossaries(session) == glossary_documents(bundle.documents)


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
    assert (await served(app)).lesson_out(LESSON_ADDRESS, "zh").title == "Notes on the staff"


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
    assert await stored_course(app.state.db) == (1, course_only(bundle.documents))  # untouched


def test_a_missing_document_is_named(bundle: ContentBundle) -> None:
    documents = dict(bundle.documents)
    del documents[f"{LESSON}/i18n/zh.json"]
    with pytest.raises(ContentError, match=r"i18n/zh\.json: document is missing"):
        load_bundle(MemoryDocuments(documents))
