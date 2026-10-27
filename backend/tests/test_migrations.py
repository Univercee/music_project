"""The migrations themselves, run on a scratch database: schema and the data step."""

from __future__ import annotations

import asyncio
import json
import os
import re
import uuid
from collections.abc import AsyncIterator, Callable
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import make_url, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from app.content.catalog_store import LessonRow, get_course, read_course_documents
from app.content.repository import ContentBundle, MemoryDocuments, load_bundle
from app.content.store import glossary_documents
from app.core.config import get_settings
from tests.conftest import TEST_DATABASE_URL

pytestmark = pytest.mark.db

BACKEND = Path(__file__).resolve().parents[1]
Migrate = Callable[[str], "asyncio.Future[None]"]
# The last revision the release before roles and the catalog can run against:
# everything up to it only adds. What comes after takes away what that release needs.
EXPANDED = "0008"
# The last revision at which an account holds a set of roles (`user_roles`).
ROLE_SETS = "0009"
# One role per account, with the sets still there for the release that reads them.
ONE_ROLE_EXPANDED = "0010"
# The last revision at which a course, a topic and a lesson go by an id somebody typed.
TYPED_IDS = "0011"


@pytest.fixture
async def scratch() -> AsyncIterator[tuple[AsyncEngine, Migrate]]:
    """An empty database that exists for one test, and a way to migrate it."""
    assert TEST_DATABASE_URL
    name = f"easymusic_migration_{uuid.uuid4().hex[:12]}"
    server = create_async_engine(TEST_DATABASE_URL, isolation_level="AUTOCOMMIT")
    async with server.connect() as connection:
        await connection.execute(text(f"CREATE DATABASE {name}"))
    url = make_url(TEST_DATABASE_URL).set(database=name).render_as_string(hide_password=False)
    engine = create_async_engine(url)

    def run(revision: str) -> None:
        # Alembic's environment reads the URL from the application settings.
        previous = os.environ.get("APP_DATABASE_URL")
        os.environ["APP_DATABASE_URL"] = url
        get_settings.cache_clear()
        try:
            config = Config(str(BACKEND / "alembic.ini"))
            # "-0008" goes back down to that revision.
            if revision.startswith("-"):
                command.downgrade(config, revision[1:])
            else:
                command.upgrade(config, revision)
        finally:
            if previous is None:
                del os.environ["APP_DATABASE_URL"]
            else:
                os.environ["APP_DATABASE_URL"] = previous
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


OFFICIAL_EMAIL = "official@system.invalid"
OFFICIAL = "00000000-0000-4000-8000-00000000f1f1"


async def roles(engine: AsyncEngine) -> dict[str, str]:
    """The legacy single role of every account that a person registered."""
    async with engine.connect() as connection:
        rows = await connection.execute(
            text("SELECT email, role FROM users WHERE email <> :official"),
            {"official": OFFICIAL_EMAIL},
        )
        return dict(rows.all())


async def role_sets(engine: AsyncEngine) -> dict[str, list[str]]:
    async with engine.connect() as connection:
        rows = await connection.execute(
            text(
                "SELECT u.email, array_agg(r.role ORDER BY r.role) FROM users u "
                "JOIN user_roles r ON r.user_id = u.id GROUP BY u.email"
            )
        )
        return {email: list(held) for email, held in rows.all()}


async def test_the_only_account_of_an_installation_becomes_admin(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await migrate("0001")
    await add_user(engine, "owner@example.com")
    await migrate(EXPANDED)
    assert await roles(engine) == {"owner@example.com": "admin"}


async def test_nobody_is_promoted_when_there_are_several_accounts(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await migrate("0001")
    await add_user(engine, "one@example.com")
    await add_user(engine, "two@example.com")
    await migrate(EXPANDED)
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
    await migrate(ROLE_SETS)
    async with engine.connect() as connection:
        assert (await connection.execute(text("SELECT texts FROM attempts"))).scalar_one() == {}
        tables = await connection.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        )
        assert {"content_documents", "content_meta"} <= {name for (name,) in tables}


async def test_single_roles_become_sets_and_admins_keep_no_permissions(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await migrate("0002")
    await add_user(engine, "learner@example.com")
    await add_user(engine, "editor@example.com")
    async with engine.begin() as connection:
        await connection.execute(
            text("UPDATE users SET role = 'admin' WHERE email = 'editor@example.com'")
        )
    await migrate(EXPANDED)

    assert await role_sets(engine) == {
        "learner@example.com": ["student"],
        "editor@example.com": ["admin", "student"],
    }
    async with engine.connect() as connection:
        assert (
            await connection.execute(text("SELECT count(*) FROM admin_permissions"))
        ).scalar_one() == 0
        # The legacy column is untouched: the previous release still reads it.
    assert await roles(engine) == {"learner@example.com": "user", "editor@example.com": "admin"}


async def test_existing_accounts_stay_confirmed_and_the_official_owner_appears(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await migrate("0002")
    await add_user(engine, "learner@example.com")
    await migrate(ROLE_SETS)
    async with engine.connect() as connection:
        rows = await connection.execute(
            text("SELECT email, email_verified_at IS NOT NULL, password_hash, id::text FROM users")
        )
        accounts = {email: (verified, password, key) for email, verified, password, key in rows}
    assert accounts["learner@example.com"][0] is True
    # The owner of the official course: no usable password, not confirmed, no roles yet.
    assert accounts[OFFICIAL_EMAIL] == (False, "!", OFFICIAL)
    assert OFFICIAL_EMAIL not in await role_sets(engine)


async def test_an_account_written_by_the_previous_release_counts_as_confirmed(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await migrate(EXPANDED)
    await add_user(engine, "late@example.com")  # an insert that does not know the new columns
    async with engine.connect() as connection:
        verified = await connection.execute(
            text("SELECT email_verified_at IS NOT NULL FROM users WHERE email = 'late@example.com'")
        )
        assert verified.scalar_one() is True


async def test_the_schema_allows_exactly_one_root(scratch: tuple[AsyncEngine, Migrate]) -> None:
    engine, migrate = scratch
    await migrate(ROLE_SETS)
    await add_user(engine, "one@example.com")
    await add_user(engine, "two@example.com")
    grant = text(
        "INSERT INTO user_roles (user_id, role) SELECT id, :role FROM users WHERE email = :email"
    )
    async with engine.begin() as connection:
        await connection.execute(grant, {"role": "root", "email": "one@example.com"})
        # Other roles may be held by as many accounts as you like.
        await connection.execute(grant, {"role": "admin", "email": "one@example.com"})
        await connection.execute(grant, {"role": "admin", "email": "two@example.com"})
    with pytest.raises(IntegrityError, match="uq_user_roles_single_root"):
        async with engine.begin() as connection:
            await connection.execute(grant, {"role": "root", "email": "two@example.com"})
    with pytest.raises(IntegrityError, match="ck_user_roles_known_role"):
        async with engine.begin() as connection:
            await connection.execute(grant, {"role": "owner", "email": "two@example.com"})


# ------------------------------------------------------------------ 0004: the catalog


async def store_documents(engine: AsyncEngine, documents: dict[str, object]) -> None:
    """Fill content_documents the way the release before the catalog did."""
    async with engine.begin() as connection:
        await connection.execute(text("INSERT INTO content_meta (id, revision) VALUES (1, 1)"))
        await connection.execute(
            text(
                "INSERT INTO content_documents (path, body, updated_at) "
                "VALUES (:path, CAST(:body AS json), now())"
            ),
            [
                {"path": path, "body": json.dumps(body, ensure_ascii=False)}
                for path, body in documents.items()
            ],
        )


async def test_the_course_moves_into_the_catalog_and_to_the_official_account(
    scratch: tuple[AsyncEngine, Migrate], bundle: ContentBundle
) -> None:
    engine, migrate = scratch
    await migrate("0003")
    await store_documents(engine, bundle.documents)
    await add_user(engine, "learner@example.com")
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO attempts (id, user_id, kind, target_id, content_version, seed, items, "
                "feedback_mode, pass_score, status, started_at) SELECT :id, id, 'lesson_test', "
                "'notes-on-the-staff', 'v', 1, '[]', 'on_finish', 1, 'finished', now() "
                "FROM users WHERE email = 'learner@example.com'"
            ),
            {"id": uuid.uuid4()},
        )
    await migrate(ROLE_SETS)

    async with AsyncSession(engine) as session:
        course = await get_course(session, "solfeggio-basics")
        assert course is not None
        # Exactly the documents there were, now as rows; the glossaries are not part of it.
        expected = {k: v for k, v in bundle.documents.items() if not k.startswith("glossary/")}
        assert await read_course_documents(session, course) == expected
        assert (str(course.owner_id), course.visibility) == (OFFICIAL, "public")
        assert (course.archived, course.moderation_state, course.version) == (False, "ok", 1)
        assert course.summary["topicCount"] == len(bundle.topics)
        assert course.summary["lessonCount"] == len(bundle.lessons)
        assert course.summary["title"]["ru"] == "Сольфеджио: основы"
        assert "solfeggio: the basics" in course.search_text
        lesson = await session.get(LessonRow, "notes-on-the-staff")
        assert lesson is not None
        assert (lesson.course_id, lesson.topic_id) == ("solfeggio-basics", "notation-basics")
        assert lesson.summary["title"]["en"] == "Notes on the staff"
        steps = len(bundle.lessons["notes-on-the-staff"].steps)
        assert lesson.summary["stepCount"] == steps and str(lesson.owner_id) == OFFICIAL
        # The migrated rows load like any stored course.
        documents = {**expected, **glossary_documents(bundle.documents)}
        assert load_bundle(MemoryDocuments(documents)).version == bundle.version

    async with engine.connect() as connection:
        roots = await connection.execute(text("SELECT root_kind, root_id FROM attempts"))
        assert roots.all() == [("course", "solfeggio-basics")]


async def test_the_previous_release_can_no_longer_overwrite_the_course(
    scratch: tuple[AsyncEngine, Migrate], bundle: ContentBundle
) -> None:
    engine, migrate = scratch
    await migrate("0003")
    await store_documents(engine, bundle.documents)
    await migrate(EXPANDED)

    # Its editor wrote to content_documents: that would now be lost without a trace.
    for statement in (
        "UPDATE content_documents SET updated_at = now() WHERE path = 'course.json'",
        "DELETE FROM content_documents WHERE path = 'course.json'",
        ADD_DOCUMENT,
    ):
        with pytest.raises(DBAPIError, match="stored in the catalog now"):
            async with engine.begin() as connection:
                await connection.execute(text(statement))
    # The glossaries still live there and stay writable.
    async with engine.begin() as connection:
        await connection.execute(
            text("UPDATE content_documents SET updated_at = now() WHERE path LIKE 'glossary/%'")
        )
        kept = await connection.execute(text("SELECT count(*) FROM content_documents"))
        assert kept.scalar_one() == len(bundle.documents)  # it keeps serving what it had


async def test_a_new_installation_has_an_empty_catalog_until_it_starts(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await migrate(ROLE_SETS)
    async with engine.connect() as connection:
        for table in ("courses", "topics", "lessons"):
            count = await connection.execute(text(f"SELECT count(*) FROM {table}"))
            assert count.scalar_one() == 0
    # A lesson is in a topic of a course, or in neither.
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO courses (id, owner_id, visibility, archived, moderation_state, body, "
                "texts, summary, search_text, version, created_at, updated_at) VALUES ('c', "
                f"'{OFFICIAL}', 'private', false, 'ok', '{{}}', '{{}}', '{{}}', '', 1, "
                "now(), now())"
            )
        )
    lesson = (
        "INSERT INTO lessons (id, owner_id, course_id, topic_id, visibility, archived, "
        "moderation_state, body, texts, summary, search_text, version, created_at, updated_at) "
        f"VALUES ('l', '{OFFICIAL}', :course, NULL, :visibility, false, 'ok', '{{}}', '{{}}', "
        "'{}', '', 1, now(), now())"
    )
    with pytest.raises(IntegrityError, match="ck_lessons_in_a_topic_or_alone"):
        async with engine.begin() as connection:
            await connection.execute(text(lesson), {"course": "c", "visibility": "private"})
    with pytest.raises(IntegrityError, match="ck_lessons_known_visibility"):
        async with engine.begin() as connection:
            await connection.execute(text(lesson), {"course": None, "visibility": "secret"})
    async with engine.begin() as connection:
        await connection.execute(text(lesson), {"course": None, "visibility": "public"})


# ------------------------------------------------------------------ 0009: the contract


ADD_DOCUMENT = (
    "INSERT INTO content_documents (path, body, updated_at) VALUES ('x.json', '{}', now())"
)


async def columns(engine: AsyncEngine, table: str) -> dict[str, str | None]:
    """Each column of a table with its default."""
    async with engine.connect() as connection:
        rows = await connection.execute(
            text(
                "SELECT column_name, column_default FROM information_schema.columns "
                "WHERE table_name = :table"
            ),
            {"table": table},
        )
        return dict(rows.all())


async def test_everything_before_the_contract_only_adds(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await migrate("0002")
    before = await columns(engine, "users")
    await migrate(EXPANDED)
    after = await columns(engine, "users")
    # The previous release finds every column it knew, as it knew it.
    assert before.items() <= after.items()
    assert "role" in after


async def test_the_contract_gives_late_accounts_their_roles_and_drops_the_single_role(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await migrate(EXPANDED)
    # Written by the previous release while both ran: a role in the column, no rows.
    await add_user(engine, "late@example.com")
    await add_user(engine, "late-admin@example.com")
    # Written by this release: rows, and whatever the column defaulted to.
    await add_user(engine, "teacher@example.com")
    async with engine.begin() as connection:
        await connection.execute(
            text("UPDATE users SET role = 'admin' WHERE email = 'late-admin@example.com'")
        )
        await connection.execute(
            text(
                "INSERT INTO user_roles (user_id, role) SELECT id, r FROM users, "
                "unnest(ARRAY['student', 'teacher']) AS r WHERE email = 'teacher@example.com'"
            )
        )
    await migrate(ROLE_SETS)

    assert await role_sets(engine) == {
        "late@example.com": ["student"],
        "late-admin@example.com": ["admin", "student"],
        "teacher@example.com": ["student", "teacher"],
    }
    assert "role" not in await columns(engine, "users")
    # Nobody was made an admin with rights: those are given by root, one by one.
    async with engine.connect() as connection:
        granted = await connection.execute(text("SELECT count(*) FROM admin_permissions"))
        assert granted.scalar_one() == 0


async def test_after_the_contract_an_account_is_confirmed_only_by_its_owner(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await migrate(EXPANDED)
    await add_user(engine, "before@example.com")
    await migrate(ROLE_SETS)
    await add_user(engine, "after@example.com")
    async with engine.connect() as connection:
        rows = await connection.execute(
            text(
                "SELECT email, email_verified_at IS NOT NULL FROM users "
                "WHERE email LIKE '%@example.com'"
            )
        )
        assert dict(rows.all()) == {"before@example.com": True, "after@example.com": False}
    assert (await columns(engine, "users"))["email_verified_at"] is None


async def test_the_contract_removes_the_old_course_and_lets_documents_be_written_again(
    scratch: tuple[AsyncEngine, Migrate], bundle: ContentBundle
) -> None:
    engine, migrate = scratch
    await migrate("0003")
    await store_documents(engine, bundle.documents)
    await migrate(ROLE_SETS)

    glossaries = glossary_documents(bundle.documents)
    async with engine.begin() as connection:
        paths = await connection.execute(text("SELECT path FROM content_documents"))
        assert {path for (path,) in paths} == set(glossaries)
        # The course itself is where 0004 put it.
        courses = await connection.execute(text("SELECT id FROM courses"))
        assert courses.scalars().all() == ["solfeggio-basics"]
        # Nothing guards the table any more: it is an ordinary one again.
        await connection.execute(text(ADD_DOCUMENT))
        await connection.execute(text("DELETE FROM content_documents WHERE path = 'x.json'"))
        triggers = await connection.execute(
            text("SELECT count(*) FROM pg_trigger WHERE tgname = 'content_documents_frozen'")
        )
        assert triggers.scalar_one() == 0


async def test_attempts_started_through_the_previous_release_are_tied_to_the_course(
    scratch: tuple[AsyncEngine, Migrate], bundle: ContentBundle
) -> None:
    engine, migrate = scratch
    await migrate("0003")
    await store_documents(engine, bundle.documents)
    await add_user(engine, "learner@example.com")
    await migrate(EXPANDED)
    # The previous release, still running, starts a test: it knows no course ids.
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO attempts (id, user_id, kind, target_id, content_version, seed, items, "
                "texts, feedback_mode, pass_score, status, started_at) SELECT :id, id, "
                "'lesson_test', 'notes-on-the-staff', 'v', 1, '[]', '{}', 'on_finish', 1, "
                "'in_progress', now() FROM users WHERE email = 'learner@example.com'"
            ),
            {"id": uuid.uuid4()},
        )
        unknown = await connection.execute(text("SELECT root_kind, root_id FROM attempts"))
        assert unknown.all() == [(None, None)]
    await migrate(ROLE_SETS)
    async with engine.connect() as connection:
        roots = await connection.execute(text("SELECT root_kind, root_id FROM attempts"))
        assert roots.all() == [("course", "solfeggio-basics")]


async def test_an_installation_without_a_course_contracts_too(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await migrate(EXPANDED)
    await add_user(engine, "learner@example.com")
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO attempts (id, user_id, kind, target_id, content_version, seed, items, "
                "texts, feedback_mode, pass_score, status, started_at) SELECT :id, id, 'practice', "
                "'l/s', 'v', 1, '[]', '{}', 'immediate', 1, 'finished', now() FROM users "
                "WHERE email = 'learner@example.com'"
            ),
            {"id": uuid.uuid4()},
        )
    await migrate(ROLE_SETS)
    async with engine.connect() as connection:
        # There is no course to tie it to: it stays as it was, and is simply not listed.
        roots = await connection.execute(text("SELECT root_kind, root_id FROM attempts"))
        assert roots.all() == [(None, None)]


async def test_the_contract_can_be_taken_back_except_for_the_documents(
    scratch: tuple[AsyncEngine, Migrate], bundle: ContentBundle
) -> None:
    engine, migrate = scratch
    await migrate("0003")
    await store_documents(engine, bundle.documents)
    await add_user(engine, "learner@example.com")
    await add_user(engine, "editor@example.com")
    async with engine.begin() as connection:
        await connection.execute(
            text("UPDATE users SET role = 'admin' WHERE email = 'editor@example.com'")
        )
    await migrate(ROLE_SETS)
    await migrate(f"-{EXPANDED}")

    # The single role is back, read from the rows...
    assert await roles(engine) == {"learner@example.com": "user", "editor@example.com": "admin"}
    assert (await columns(engine, "users"))["email_verified_at"] == "now()"
    # ...and so is the guard. The course documents are not: they live in the catalog.
    with pytest.raises(DBAPIError, match="stored in the catalog now"):
        async with engine.begin() as connection:
            await connection.execute(text(ADD_DOCUMENT))
    async with engine.connect() as connection:
        left = await connection.execute(text("SELECT count(*) FROM content_documents"))
        assert left.scalar_one() == len(glossary_documents(bundle.documents))
    # And forward again, as a second attempt at the upgrade would go.
    await migrate(ROLE_SETS)
    assert "role" not in await columns(engine, "users")


# ------------------------------------------------- 0010 and 0011: one role per account


async def give_roles(engine: AsyncEngine, email: str, *held: str) -> None:
    """Write an account the way the release with sets of roles did: the account, then its rows."""
    async with engine.begin() as connection:
        key = uuid.uuid4()
        await connection.execute(
            text(
                "INSERT INTO users (id, email, password_hash, display_name, locale, settings, "
                "created_at) VALUES (:id, :email, 'x', 'A', 'en', '{}', now())"
            ),
            {"id": key, "email": email},
        )
        for role in held:
            await connection.execute(
                text("INSERT INTO user_roles (user_id, role) VALUES (:id, :role)"),
                {"id": key, "role": role},
            )


async def one_role(engine: AsyncEngine) -> dict[str, str]:
    async with engine.connect() as connection:
        rows = await connection.execute(
            text("SELECT email, role FROM users WHERE email <> :official"),
            {"official": OFFICIAL_EMAIL},
        )
        return dict(rows.all())


HELD = {
    "student@example.com": ["student"],
    "teacher@example.com": ["student", "teacher"],
    "admin@example.com": ["admin", "student"],
    "both@example.com": ["admin", "student", "teacher"],
    "root@example.com": ["admin", "root"],
}


async def test_every_account_keeps_the_highest_of_its_roles(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await migrate(ROLE_SETS)
    for email, held in HELD.items():
        await give_roles(engine, email, *held)
    # An account that somehow has no rows at all is a student.
    await give_roles(engine, "bare@example.com")
    await migrate(ONE_ROLE_EXPANDED)

    assert await one_role(engine) == {
        "student@example.com": "student",
        "teacher@example.com": "teacher",
        "admin@example.com": "admin",
        "both@example.com": "admin",
        "root@example.com": "root",
        "bare@example.com": "student",
    }
    # The previous release still finds the sets as it left them.
    assert await role_sets(engine) == HELD


async def test_the_release_with_sets_of_roles_keeps_working_beside_this_one(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await migrate(ONE_ROLE_EXPANDED)

    # It registers a teacher: the account, then two rows. The one role follows.
    await give_roles(engine, "theirs@example.com", "student", "teacher")
    assert (await one_role(engine))["theirs@example.com"] == "teacher"
    # It makes the teacher an admin too, then takes that away again.
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO user_roles (user_id, role) "
                "SELECT id, 'admin' FROM users WHERE email = 'theirs@example.com'"
            )
        )
    assert (await one_role(engine))["theirs@example.com"] == "admin"
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "DELETE FROM user_roles WHERE role = 'admin' AND user_id = "
                "(SELECT id FROM users WHERE email = 'theirs@example.com')"
            )
        )
    assert (await one_role(engine))["theirs@example.com"] == "teacher"
    assert (await role_sets(engine))["theirs@example.com"] == ["student", "teacher"]


async def test_this_release_writes_one_role_and_the_sets_follow(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await migrate(ONE_ROLE_EXPANDED)

    # This release registers an account with a role and no rows: they appear at commit.
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO users (id, email, password_hash, display_name, locale, settings, "
                "created_at, role) VALUES (:id, 'ours@example.com', 'x', 'A', 'en', '{}', "
                "now(), 'teacher')"
            ),
            {"id": uuid.uuid4()},
        )
    assert (await role_sets(engine))["ours@example.com"] == ["student", "teacher"]

    # It changes the role: the set is rewritten to what the previous release expects.
    for role, held in [
        ("admin", ["admin", "student"]),
        ("student", ["student"]),
        ("root", ["admin", "root"]),
    ]:
        async with engine.begin() as connection:
            await connection.execute(
                text("UPDATE users SET role = :role WHERE email = 'ours@example.com'"),
                {"role": role},
            )
        assert (await role_sets(engine))["ours@example.com"] == held
        assert (await one_role(engine))["ours@example.com"] == role


async def test_there_is_one_root_and_only_known_roles_in_the_column_too(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await migrate(ROLE_SETS)
    await give_roles(engine, "root@example.com", "admin", "root")
    await give_roles(engine, "learner@example.com", "student")
    await migrate("head")

    with pytest.raises(IntegrityError, match="uq_users_single_root"):
        async with engine.begin() as connection:
            await connection.execute(
                text("UPDATE users SET role = 'root' WHERE email = 'learner@example.com'")
            )
    with pytest.raises(IntegrityError, match="ck_users_known_role"):
        async with engine.begin() as connection:
            await connection.execute(
                text("UPDATE users SET role = 'owner' WHERE email = 'learner@example.com'")
            )


async def tables(engine: AsyncEngine) -> set[str]:
    async with engine.connect() as connection:
        rows = await connection.execute(
            text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
        )
        return set(rows.scalars())


async def leftovers(engine: AsyncEngine) -> list[str]:
    """Functions and triggers of 0010 that are still in the database."""
    async with engine.connect() as connection:
        functions = await connection.execute(
            text("SELECT proname FROM pg_proc WHERE proname LIKE 'easymusic\\_%' ORDER BY proname")
        )
        triggers = await connection.execute(
            text("SELECT tgname FROM pg_trigger WHERE tgname LIKE 'easymusic\\_%' ORDER BY tgname")
        )
        return [*functions.scalars(), *triggers.scalars()]


async def test_the_contract_drops_the_sets_and_everything_that_kept_them(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await migrate(ONE_ROLE_EXPANDED)
    # Written by the previous release while both ran.
    await give_roles(engine, "late@example.com", "student", "teacher")
    assert len(await leftovers(engine)) == 7
    await migrate("head")

    assert "user_roles" not in await tables(engine)
    assert await leftovers(engine) == []
    assert await one_role(engine) == {"late@example.com": "teacher"}
    # Accounts are written as before, now with nothing following them.
    async with engine.begin() as connection:
        await connection.execute(
            text("UPDATE users SET role = 'admin' WHERE email = 'late@example.com'")
        )
    assert await one_role(engine) == {"late@example.com": "admin"}


async def test_the_contract_can_be_taken_back(scratch: tuple[AsyncEngine, Migrate]) -> None:
    engine, migrate = scratch
    await migrate(ROLE_SETS)
    for email, held in HELD.items():
        await give_roles(engine, email, *held)
    await migrate("head")
    await migrate(f"-{ONE_ROLE_EXPANDED}")

    # The sets are back, as the previous release would have written them for each role...
    held = await role_sets(engine)
    # (The owner of the official course, which the migrations create, is a student until
    # it is given its credentials.)
    assert held.pop(OFFICIAL_EMAIL) == ["student"]
    assert held == {**HELD, "both@example.com": ["admin", "student"]}
    # ...and kept in step again.
    async with engine.begin() as connection:
        await connection.execute(
            text("UPDATE users SET role = 'teacher' WHERE email = 'student@example.com'")
        )
    assert (await role_sets(engine))["student@example.com"] == ["student", "teacher"]

    # Further back there is no single role at all.
    await migrate(f"-{ROLE_SETS}")
    assert "role" not in await columns(engine, "users")
    assert await leftovers(engine) == []
    # And forward again, as a second attempt at the upgrade would go.
    await migrate("head")
    assert (await one_role(engine))["both@example.com"] == "admin"


# ---------------------------------------------------------------- 0012: addresses

IDS = """
    SELECT 'course', id FROM courses UNION ALL
    SELECT 'topic', id || ' in ' || course_id FROM topics UNION ALL
    SELECT 'lesson', id || ' in ' || coalesce(course_id, '-') || ' / ' || coalesce(topic_id, '-')
        FROM lessons UNION ALL
    SELECT 'attempt:' || kind, target_id || ' of ' || coalesce(root_kind || ' ' || root_id, '-')
        FROM attempts UNION ALL
    SELECT 'progress', lesson_id FROM lesson_progress UNION ALL
    SELECT 'progress', topic_id FROM topic_progress UNION ALL
    SELECT 'grant', coalesce(course_id, lesson_id) FROM access_grants UNION ALL
    SELECT 'case:' || target_kind, target_id FROM moderation_cases WHERE target_kind <> 'user'
"""


async def every_id(engine: AsyncEngine) -> set[tuple[str, str]]:
    """Every id of content, and every reference to one, in the database."""
    async with engine.connect() as connection:
        return {(kind, key) for kind, key in (await connection.execute(text(IDS))).all()}


def first_topic_only(documents: dict[str, object]) -> dict[str, object]:
    """The course as that release had it: one topic, whatever the course has grown to."""
    keep = "topics/notation-basics/"
    course = documents["course.json"]
    assert isinstance(course, dict)
    return {
        path: {**course, "topics": ["notation-basics"]} if path == "course.json" else body
        for path, body in documents.items()
        if not path.startswith("topics/") or path.startswith(keep)
    }


async def with_typed_ids(
    engine: AsyncEngine, migrate: Migrate, documents: dict[str, object]
) -> None:
    """An installation of the previous release with a course, a lesson that stands
    alone, and a learner who has been through them."""
    await migrate("0003")
    await store_documents(engine, first_topic_only(documents))
    for email in ("teacher@example.com", "anna@example.com", "namesake@example.com"):
        await add_user(engine, email)
    await add_user(engine, "words@example.com")
    await add_user(engine, "help@example.com")
    await migrate(TYPED_IDS)
    statements = [
        "UPDATE users SET display_name = 'Борис Петров' WHERE email = 'teacher@example.com'",
        "UPDATE users SET display_name = 'Анна', created_at = now() - interval '2 days' "
        "WHERE email = 'anna@example.com'",
        "UPDATE users SET display_name = 'Анна', created_at = now() - interval '1 day' "
        "WHERE email = 'namesake@example.com'",
        # No letter of it can be written in Latin ones.
        "UPDATE users SET display_name = '三和弦' WHERE email = 'words@example.com'",
        # The name of a page of the application.
        "UPDATE users SET display_name = 'Help' WHERE email = 'help@example.com'",
        # A lesson that stands alone, written by the teacher.
        "INSERT INTO lessons (id, owner_id, visibility, archived, moderation_state, body, texts, "
        "summary, search_text, version, created_at, updated_at, locales, default_locale) "
        "SELECT 'my-lesson', u.id, 'private', false, 'ok', l.body, l.texts, l.summary, "
        "l.search_text, 1, now(), now(), '[\"en\"]', 'en' FROM lessons l, users u "
        "WHERE l.id = 'notes-on-the-staff' AND u.email = 'teacher@example.com'",
    ]
    attempts = [
        ("lesson_test", "notes-on-the-staff", "course", "solfeggio-basics"),
        ("practice", "notes-on-the-staff/read-notes", "course", "solfeggio-basics"),
        ("topic_check", "notation-basics", "course", "solfeggio-basics"),
        ("lesson_test", "my-lesson", "lesson", "my-lesson"),
        ("practice", "my-lesson/step-1", "lesson", "my-lesson"),
        # Of a lesson that has since been removed: nothing to rename it after.
        ("lesson_test", "gone-lesson", None, None),
    ]
    async with engine.begin() as connection:
        for statement in statements:
            await connection.execute(text(statement))
        for kind, target, root_kind, root_id in attempts:
            await connection.execute(
                text(
                    "INSERT INTO attempts (id, user_id, kind, target_id, root_kind, root_id, "
                    "content_version, seed, items, feedback_mode, pass_score, status, started_at) "
                    "SELECT :id, id, :kind, :target, :root_kind, :root_id, 'v', 1, '[]', "
                    "'on_finish', 1, 'finished', now() FROM users WHERE email = 'anna@example.com'"
                ),
                {
                    "id": uuid.uuid4(),
                    "kind": kind,
                    "target": target,
                    "root_kind": root_kind,
                    "root_id": root_id,
                },
            )
        for statement in (
            "INSERT INTO lesson_progress (user_id, lesson_id, status, last_step, updated_at) "
            "SELECT id, 'notes-on-the-staff', 'completed', 3, now() FROM users "
            "WHERE email = 'anna@example.com'",
            "INSERT INTO lesson_progress (user_id, lesson_id, status, last_step, updated_at) "
            "SELECT id, 'my-lesson', 'in_progress', 1, now() FROM users "
            "WHERE email = 'anna@example.com'",
            "INSERT INTO topic_progress (user_id, topic_id, status, updated_at) "
            "SELECT id, 'notation-basics', 'in_progress', now() FROM users "
            "WHERE email = 'anna@example.com'",
            "INSERT INTO access_grants (id, lesson_id, student_id, created_at) "
            "SELECT gen_random_uuid(), 'my-lesson', id, now() FROM users "
            "WHERE email = 'anna@example.com'",
            "INSERT INTO access_grants (id, course_id, student_id, created_at) "
            "SELECT gen_random_uuid(), 'solfeggio-basics', id, now() FROM users "
            "WHERE email = 'anna@example.com'",
            "INSERT INTO moderation_cases (id, target_kind, target_id, reason, status, created_at) "
            "VALUES (gen_random_uuid(), 'course', 'solfeggio-basics', 'why', 'open', now())",
            "INSERT INTO moderation_cases (id, target_kind, target_id, reason, status, created_at) "
            "VALUES (gen_random_uuid(), 'lesson', 'my-lesson', 'why', 'open', now())",
        ):
            await connection.execute(text(statement))


TYPED = {
    ("course", "solfeggio-basics"),
    ("topic", "notation-basics in solfeggio-basics"),
    ("lesson", "notes-on-the-staff in solfeggio-basics / notation-basics"),
    ("lesson", "rhythm-and-intervals in solfeggio-basics / notation-basics"),
    ("lesson", "my-lesson in - / -"),
    ("attempt:lesson_test", "notes-on-the-staff of course solfeggio-basics"),
    ("attempt:practice", "notes-on-the-staff/read-notes of course solfeggio-basics"),
    ("attempt:topic_check", "notation-basics of course solfeggio-basics"),
    ("attempt:lesson_test", "my-lesson of lesson my-lesson"),
    ("attempt:practice", "my-lesson/step-1 of lesson my-lesson"),
    ("attempt:lesson_test", "gone-lesson of -"),
    ("progress", "notes-on-the-staff"),
    ("progress", "my-lesson"),
    ("progress", "notation-basics"),
    ("grant", "my-lesson"),
    ("grant", "solfeggio-basics"),
    ("case:course", "solfeggio-basics"),
    ("case:lesson", "my-lesson"),
}


async def test_every_account_gets_a_handle_made_from_its_name(
    scratch: tuple[AsyncEngine, Migrate], bundle: ContentBundle
) -> None:
    engine, migrate = scratch
    await with_typed_ids(engine, migrate, bundle.documents)
    await migrate("head")
    async with engine.connect() as connection:
        rows = await connection.execute(text("SELECT email, handle FROM users"))
        handles = dict(rows.all())
    assert handles == {
        # Transliterated, and what two accounts share goes to the older one.
        "teacher@example.com": "boris-petrov",
        "anna@example.com": "anna",
        "namesake@example.com": "anna-2",
        # Nothing to transliterate: the fallback, which is itself a word addresses keep
        # for themselves, so it is numbered. A page's name: not as it is either.
        "words@example.com": "user-2",
        "help@example.com": "help-2",
        # The owner of the official course was never named by anybody: it is called
        # after the product, as the application will call it when it starts.
        OFFICIAL_EMAIL: "easymusic",
    }
    # Nobody else can take one of them afterwards.
    with pytest.raises(IntegrityError, match="uq_users_handle"):
        async with engine.begin() as connection:
            await connection.execute(
                text("UPDATE users SET handle = 'anna' WHERE email = 'namesake@example.com'")
            )


async def test_ids_become_addresses_and_everything_that_refers_to_them_follows(
    scratch: tuple[AsyncEngine, Migrate], bundle: ContentBundle
) -> None:
    engine, migrate = scratch
    await with_typed_ids(engine, migrate, bundle.documents)
    assert await every_id(engine) == TYPED
    # Not further: 0014 removes access that no teacher-student link stands behind.
    await migrate(ADDRESSES)

    course = "easymusic/solfeggio-basics"
    topic, lesson = f"{course}/notation-basics", f"{course}/notes-on-the-staff"
    alone = "boris-petrov/-/my-lesson"
    assert await every_id(engine) == {
        ("course", course),
        ("topic", f"{topic} in {course}"),
        ("lesson", f"{lesson} in {course} / {topic}"),
        ("lesson", f"{course}/rhythm-and-intervals in {course} / {topic}"),
        # A lesson that stands alone: its author, and "-" where a course would be.
        ("lesson", f"{alone} in - / -"),
        ("attempt:lesson_test", f"{lesson} of course {course}"),
        # A practice is a step of a lesson: the step stays at the end.
        ("attempt:practice", f"{lesson}/read-notes of course {course}"),
        ("attempt:topic_check", f"{topic} of course {course}"),
        ("attempt:lesson_test", f"{alone} of lesson {alone}"),
        ("attempt:practice", f"{alone}/step-1 of lesson {alone}"),
        # What it was a test of is gone; it is kept as it was.
        ("attempt:lesson_test", "gone-lesson of -"),
        ("progress", lesson),
        ("progress", alone),
        ("progress", topic),
        ("grant", alone),
        ("grant", course),
        ("case:course", course),
        ("case:lesson", alone),
    }

    # The documents inside are what they were: they name things by the last part.
    async with AsyncSession(engine) as session:
        stored = await get_course(session, course)
        assert stored is not None
        expected = {
            k: v
            for k, v in first_topic_only(bundle.documents).items()
            if not k.startswith("glossary/")
        }
        assert await read_course_documents(session, stored) == expected
        row = await session.get(LessonRow, alone)
        assert row is not None and row.body["id"] == "notes-on-the-staff"
    # And what refers to a row still cannot refer to nothing.
    with pytest.raises(IntegrityError, match="fk_lessons_course_id_courses"):
        async with engine.begin() as connection:
            await connection.execute(
                text("UPDATE lessons SET course_id = 'nobody/nothing' WHERE id = :id"),
                {"id": lesson},
            )


async def test_addresses_can_be_taken_back(
    scratch: tuple[AsyncEngine, Migrate], bundle: ContentBundle
) -> None:
    engine, migrate = scratch
    await with_typed_ids(engine, migrate, bundle.documents)
    # Not further: 0014 removes access that no teacher-student link stands behind.
    await migrate(ADDRESSES)
    await migrate(f"-{TYPED_IDS}")
    assert await every_id(engine) == TYPED
    assert "handle" not in await columns(engine, "users")
    # And forward again, as a second attempt at the upgrade would go.
    await migrate("head")
    assert ("course", "easymusic/solfeggio-basics") in await every_id(engine)


async def test_an_official_account_somebody_named_keeps_a_handle_of_that_name(
    scratch: tuple[AsyncEngine, Migrate], bundle: ContentBundle
) -> None:
    engine, migrate = scratch
    await with_typed_ids(engine, migrate, bundle.documents)
    async with engine.begin() as connection:
        await connection.execute(
            text("UPDATE users SET display_name = 'Школа сольфеджио' WHERE email = :email"),
            {"email": OFFICIAL_EMAIL},
        )
    await migrate("head")
    assert ("course", "shkola-solfedzhio/solfeggio-basics") in await every_id(engine)


async def test_an_installation_without_content_gets_addresses_too(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await migrate("head")
    assert await every_id(engine) == set()
    assert "handle" in await columns(engine, "users")


# ------------------------------------------------ 0013: the handle comes with the password

ADDRESSES = "0012"


async def handles_by_email(engine: AsyncEngine) -> dict[str, str | None]:
    async with engine.connect() as connection:
        rows = await connection.execute(text("SELECT email, handle FROM users"))
        return dict(rows.all())


async def with_a_waiting_registration(engine: AsyncEngine, migrate: Migrate) -> None:
    """At the revision where every account had a handle: one that signs in, and one
    that somebody registered and whose link nobody has opened."""
    await migrate("0001")
    await add_user(engine, "finished@example.com")
    await add_user(engine, "waiting@example.com")
    await migrate(ADDRESSES)
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "UPDATE users SET password_hash = '!', email_verified_at = NULL, "
                "handle = 'squatted' WHERE email = 'waiting@example.com'"
            )
        )
        await connection.execute(
            text("UPDATE users SET handle = 'finished' WHERE email = 'finished@example.com'")
        )


async def test_unfinished_registrations_give_their_handles_back(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await with_a_waiting_registration(engine, migrate)
    await migrate("head")
    handles = await handles_by_email(engine)
    # Nobody confirmed that address: the name it was given is nobody's again...
    assert handles["waiting@example.com"] is None
    # ...while accounts that sign in, and the owner of the official course, keep theirs.
    assert handles["finished@example.com"] == "finished"
    assert handles[OFFICIAL_EMAIL] == "easymusic"
    # Several registrations can wait at once: having no handle is not a handle.
    await add_waiting(engine, "another@example.com")
    assert (await handles_by_email(engine))["another@example.com"] is None
    # A name that is taken is still taken once.
    with pytest.raises(IntegrityError, match="uq_users_handle"):
        async with engine.begin() as connection:
            await connection.execute(
                text("UPDATE users SET handle = 'finished' WHERE email = 'waiting@example.com'")
            )


async def add_waiting(engine: AsyncEngine, email: str) -> None:
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO users (id, email, password_hash, display_name, locale, settings, "
                "created_at, role) VALUES (:id, :email, '!', 'A', 'en', '{}', now(), 'student')"
            ),
            {"id": uuid.uuid4(), "email": email},
        )


async def test_the_previous_release_gets_a_handle_for_every_account_back(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await with_a_waiting_registration(engine, migrate)
    await migrate("head")
    await add_waiting(engine, "another@example.com")
    await migrate(f"-{ADDRESSES}")
    handles = await handles_by_email(engine)
    assert handles["finished@example.com"] == "finished"
    made = [handles["waiting@example.com"], handles["another@example.com"]]
    # Something that is a handle, and nobody else's: that release requires one.
    assert all(handle and re.fullmatch(r"user-[0-9a-f]{20}", handle) for handle in made)
    assert len(set(made)) == 2
    await migrate("head")
    assert (await handles_by_email(engine))["waiting@example.com"] is None


# --------------------------------- 0014: invitations work once; the roles do not overlap

HANDLE_WITH_PASSWORD = "0013"
# Invitations work once, and still count how often they were used.
SINGLE_USE = "0014"


async def person(engine: AsyncEngine, name: str, role: str) -> uuid.UUID:
    key = uuid.uuid4()
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO users (id, email, password_hash, display_name, locale, settings, "
                "created_at, role, handle) VALUES (:id, :email, 'x', 'A', 'en', '{}', now(), "
                ":role, :handle)"
            ),
            {"id": key, "email": f"{name}@example.com", "role": role, "handle": name},
        )
    return key


async def test_invitations_get_a_week_and_links_follow_the_roles(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await migrate(HANDLE_WITH_PASSWORD)
    teacher = await person(engine, "teacher", "teacher")
    colleague = await person(engine, "colleague", "teacher")
    former = await person(engine, "former", "student")
    student = await person(engine, "student", "student")
    async with engine.begin() as connection:
        for code, owner, days in (
            ("forever", teacher, None),
            ("month", teacher, 30),
            ("day", teacher, 1),
            ("orphan", former, 30),
        ):
            await connection.execute(
                text(
                    "INSERT INTO teacher_invites (code, teacher_id, created_at, expires_at, uses) "
                    "VALUES (:code, :owner, now(), now() + make_interval(days => :days), 0)"
                ),
                {"code": code, "owner": owner, "days": days},
            )
        for one, other in (
            (teacher, student),  # as it should be
            (teacher, colleague),  # a teacher who joined a colleague
            (former, student),  # of somebody who is a teacher no longer
        ):
            await connection.execute(
                text(
                    "INSERT INTO teacher_students (teacher_id, student_id, created_at) "
                    "VALUES (:one, :other, now())"
                ),
                {"one": one, "other": other},
            )
        for course, owner in (("teacher/kept", teacher), ("former/lost", former)):
            await connection.execute(
                text(
                    "INSERT INTO courses (id, owner_id, visibility, archived, moderation_state, "
                    "body, texts, summary, search_text, version, created_at, updated_at) VALUES "
                    "(:id, :owner, 'private', false, 'ok', '{}', '{}', '{}', '', 1, now(), now())"
                ),
                {"id": course, "owner": owner},
            )
        for course, reader in (
            ("teacher/kept", student),
            ("teacher/kept", colleague),
            ("former/lost", student),
        ):
            await connection.execute(
                text(
                    "INSERT INTO access_grants (id, course_id, student_id, created_at) "
                    "VALUES (:id, :course, :reader, now())"
                ),
                {"id": uuid.uuid4(), "course": course, "reader": reader},
            )

    await migrate(SINGLE_USE)
    async with engine.connect() as connection:
        invites = {
            row[0]: (row[1], row[2])
            for row in await connection.execute(
                text(
                    "SELECT code, round(extract(epoch FROM expires_at - created_at) / 86400), "
                    "revoked_at IS NOT NULL FROM teacher_invites"
                )
            )
        }
        linked = {
            (row[0], row[1])
            for row in await connection.execute(
                text("SELECT teacher_id, student_id FROM teacher_students")
            )
        }
        granted = {
            (row[0], row[1])
            for row in await connection.execute(
                text("SELECT course_id, student_id FROM access_grants")
            )
        }
    # No invitation outlives a week; a shorter one keeps its day.
    assert invites == {
        "forever": (7, False),
        "month": (7, False),
        "day": (1, False),
        "orphan": (7, True),
    }
    assert linked == {(teacher, student)}
    assert granted == {("teacher/kept", student)}
    with pytest.raises(IntegrityError, match="expires_at"):
        async with engine.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO teacher_invites (code, teacher_id, created_at, uses) "
                    "VALUES ('none', :owner, now(), 0)"
                ),
                {"owner": teacher},
            )
    # The release before can have its optional column back.
    await migrate(f"-{HANDLE_WITH_PASSWORD}")
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO teacher_invites (code, teacher_id, created_at, uses) "
                "VALUES ('none', :owner, now(), 0)"
            ),
            {"owner": teacher},
        )


# ------------------------- 0015: who accepted an invitation; the official account's name


async def test_a_used_invitation_stays_spent_and_says_so_differently(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await migrate(SINGLE_USE)
    teacher = await person(engine, "teacher", "teacher")
    async with engine.begin() as connection:
        for code, uses in (("fresh", 0), ("used", 1), ("many", 3)):
            await connection.execute(
                text(
                    "INSERT INTO teacher_invites (code, teacher_id, created_at, expires_at, uses) "
                    "VALUES (:code, :owner, now(), now() + interval '7 days', :uses)"
                ),
                {"code": code, "owner": teacher, "uses": uses},
            )

    async def state(column: str) -> dict[str, object]:
        async with engine.connect() as connection:
            rows = await connection.execute(text(f"SELECT code, {column} FROM teacher_invites"))
            return dict(rows.all())

    await migrate("head")
    assert await state("accepted_at IS NOT NULL") == {"fresh": False, "used": True, "many": True}
    # Who it was is not known for those: the count never said.
    assert set((await state("accepted_by")).values()) == {None}
    assert "uses" not in await columns(engine, "teacher_invites")

    # An account that accepted an invitation and is then removed leaves it spent.
    student = await person(engine, "student", "student")
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "UPDATE teacher_invites SET accepted_at = now(), accepted_by = :student "
                "WHERE code = 'fresh'"
            ),
            {"student": student},
        )
        await connection.execute(text("DELETE FROM users WHERE id = :id"), {"id": student})
    assert (await state("accepted_at IS NOT NULL"))["fresh"] is True
    assert (await state("accepted_by"))["fresh"] is None

    # The release before gets its count back: once for whatever was accepted.
    await migrate(f"-{SINGLE_USE}")
    assert await state("uses") == {"fresh": 1, "used": 1, "many": 1}


@pytest.mark.parametrize(
    ("named", "product", "expected"),
    [
        ("FiftyMinutesLearn", None, "EasyMusic"),
        ("FiftyMinutesLearn", "Solfeggio School", "Solfeggio School"),
        # A name somebody gave the account is the account's own.
        ("Anna's School", "Solfeggio School", "Anna's School"),
    ],
)
async def test_the_official_account_gets_the_products_name_once(
    scratch: tuple[AsyncEngine, Migrate],
    monkeypatch: pytest.MonkeyPatch,
    named: str,
    product: str | None,
    expected: str,
) -> None:
    engine, migrate = scratch
    await migrate(SINGLE_USE)
    async with engine.begin() as connection:
        await connection.execute(
            text("UPDATE users SET display_name = :name WHERE id = :id"),
            {"name": named, "id": OFFICIAL},
        )
    if product is None:
        monkeypatch.delenv("APP_NAME", raising=False)
    else:
        monkeypatch.setenv("APP_NAME", product)
    await migrate("head")
    async with engine.connect() as connection:
        name = await connection.scalar(
            text("SELECT display_name FROM users WHERE id = :id"), {"id": OFFICIAL}
        )
    assert name == expected


# ----------------------------------------------------------- 0016: the developer role

ACCEPTED_INVITES = "0015"


async def test_the_database_takes_a_developer_and_gives_the_role_back_as_student(
    scratch: tuple[AsyncEngine, Migrate],
) -> None:
    engine, migrate = scratch
    await migrate(ACCEPTED_INVITES)
    # The release before this one knows four roles, and so does its database.
    with pytest.raises(IntegrityError, match="ck_users_known_role"):
        await person(engine, "early", "developer")

    await migrate("head")
    await person(engine, "dev", "developer")
    await person(engine, "anna", "teacher")
    with pytest.raises(IntegrityError, match="ck_users_known_role"):
        await person(engine, "nobody", "operator")

    # Going back, a developer gets the interface that gives away nothing.
    await migrate(f"-{ACCEPTED_INVITES}")
    async with engine.connect() as connection:
        rows = await connection.execute(
            text("SELECT handle, role FROM users WHERE handle IN ('dev', 'anna')")
        )
        assert dict(rows.all()) == {"dev": "student", "anna": "teacher"}
