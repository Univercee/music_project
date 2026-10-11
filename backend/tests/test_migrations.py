"""The migrations themselves, run on a scratch database: schema and the data step."""

from __future__ import annotations

import asyncio
import json
import os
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
            config = Config(str(BACKEND / "alembic.ini"))
            # "-0008" goes back down to that revision.
            if revision.startswith("-"):
                command.downgrade(config, revision[1:])
            else:
                command.upgrade(config, revision)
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
        assert course.summary["topicCount"] == 1 and course.summary["lessonCount"] == 2
        assert course.summary["title"]["ru"] == "Сольфеджио: основы"
        assert "solfeggio: the basics" in course.search_text
        lesson = await session.get(LessonRow, "notes-on-the-staff")
        assert lesson is not None
        assert (lesson.course_id, lesson.topic_id) == ("solfeggio-basics", "notation-basics")
        assert lesson.summary["title"]["en"] == "Notes on the staff"
        assert lesson.summary["stepCount"] == 8 and str(lesson.owner_id) == OFFICIAL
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
            text("SELECT proname FROM pg_proc WHERE proname LIKE 'fml\\_%' ORDER BY proname")
        )
        triggers = await connection.execute(
            text("SELECT tgname FROM pg_trigger WHERE tgname LIKE 'fml\\_%' ORDER BY tgname")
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
