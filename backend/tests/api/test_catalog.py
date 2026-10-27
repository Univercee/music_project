"""The catalog over HTTP: the hub, private and public things, lessons that stand alone."""

from __future__ import annotations

import uuid
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, update

from app.attempts.models import Attempt
from app.auth.models import OFFICIAL_USER_ID, User
from app.content.catalog_store import (
    BLOCKED,
    PRIVATE,
    PUBLIC,
    CourseRow,
    LessonRow,
    create_course,
    lesson_summary,
)
from app.content.repository import ContentBundle
from app.core.db import Database
from tests.conftest import (
    COURSE,
    LEARNER_EMAIL,
    OFFICIAL_HANDLE,
    new_client,
    register,
    solution_for,
)

pytestmark = pytest.mark.db

API = "/api/v1"
LESSON_1 = f"{COURSE}/notes-on-the-staff"
# What the teacher of these tests authors is at addresses that start with their handle.
TEACHER = "teacher"


def alone(name: str) -> str:
    """The address of a lesson of theirs that stands alone."""
    return f"{TEACHER}/-/{name}"


def own(name: str) -> str:
    """The address of a course of theirs."""
    return f"{TEACHER}/{name}"


Headers = dict[str, str]


async def user_id(app: FastAPI, email: str) -> uuid.UUID:
    database: Database = app.state.db
    async with database.session_factory() as session:
        found = await session.scalar(select(User.id).where(User.email == email))
        assert found is not None
        return found


async def add_lesson(
    app: FastAPI,
    bundle: ContentBundle,
    owner: uuid.UUID,
    key: str,
    *,
    visibility: str = PUBLIC,
    title: str = "Standalone",
    **columns: Any,
) -> None:
    """Store a lesson that stands alone: a copy of the first course lesson under a new id."""
    source = "topics/notation-basics/lessons/notes-on-the-staff"
    body = {**bundle.documents[f"{source}/lesson.json"], "id": key}
    texts = {
        locale: {**bundle.documents[f"{source}/i18n/{locale}.json"], "title": f"{title} ({locale})"}
        for locale in ("en", "ru")
    }
    summary, search = lesson_summary(body, texts)
    database: Database = app.state.db
    async with database.session_factory() as session, session.begin():
        session.add(
            LessonRow(
                id=alone(key),
                owner_id=owner,
                visibility=visibility,
                locales=["en", "ru"],
                default_locale="en",
                body=body,
                texts=texts,
                summary=summary,
                search_text=search,
                **columns,
            )
        )


async def add_course(
    app: FastAPI, bundle: ContentBundle, owner: uuid.UUID, key: str, visibility: str
) -> None:
    """Store a small course of its own: a title and one empty hidden topic."""
    documents: dict[str, Any] = {
        "course.json": {**bundle.documents["course.json"], "id": key, "topics": [f"{key}-topic"]},
        **{f"i18n/{locale}.json": {"title": f"Course {key}"} for locale in ("en", "ru", "zh")},
        f"topics/{key}-topic/topic.json": {
            **bundle.documents["topics/notation-basics/topic.json"],
            "id": f"{key}-topic",
            "lessons": [],
            "retired": True,
        },
        **{
            f"topics/{key}-topic/i18n/{locale}.json": bundle.documents[
                f"topics/notation-basics/i18n/{locale}.json"
            ]
            for locale in ("en", "ru", "zh")
        },
    }
    database: Database = app.state.db
    async with database.session_factory() as session, session.begin():
        await create_course(session, documents, owner, course_id=own(key), visibility=visibility)


async def catalog(client: httpx.AsyncClient, headers: Headers, **params: Any) -> dict[str, Any]:
    response = await client.get(f"{API}/catalog", headers=headers, params=params)
    assert response.status_code == 200, response.text
    page: dict[str, Any] = response.json()
    return page


@pytest.fixture
async def teacher(app: FastAPI, client: httpx.AsyncClient) -> tuple[Headers, uuid.UUID]:
    async with new_client(app) as browser:
        headers = await register(browser, "teacher@example.com", role="teacher")
    return headers, await user_id(app, "teacher@example.com")


# ---------------------------------------------------------------------------- the hub


async def test_the_hub_lists_a_course_as_one_entry(
    client: httpx.AsyncClient, auth: Headers, bundle: ContentBundle
) -> None:
    page = await catalog(client, auth)
    assert page["nextCursor"] is None
    [course] = page["items"]
    # One card for the whole course: its lessons are not listed one by one.
    assert course == {
        "kind": "course",
        "id": COURSE,
        "title": "Solfeggio: the basics",
        "description": None,
        "author": {
            "id": str(OFFICIAL_USER_ID),
            "name": "EasyMusic",
            "handle": OFFICIAL_HANDLE,
            "official": True,
        },
        "locales": ["en", "ru", "zh"],
        "topicCount": len(bundle.topics),
        "lessonCount": len(bundle.lessons),
        "updatedAt": course["updatedAt"],
    }


async def test_the_hub_speaks_the_language_asked_for(
    client: httpx.AsyncClient, auth: Headers
) -> None:
    assert (await catalog(client, auth, lang="ru"))["items"][0]["title"] == "Сольфеджио: основы"
    # A language the course does not have: its own main language.
    assert (await catalog(client, auth, lang="fr"))["items"][0]["title"] == "Solfeggio: the basics"
    await client.patch(f"{API}/users/me", headers=auth, json={"locale": "ru"})
    assert (await catalog(client, auth))["items"][0]["title"] == "Сольфеджио: основы"


async def test_the_hub_lists_public_standalone_lessons_and_nothing_private(
    app: FastAPI,
    client: httpx.AsyncClient,
    auth: Headers,
    teacher: tuple[Headers, uuid.UUID],
    bundle: ContentBundle,
) -> None:
    _, owner = teacher
    await add_lesson(app, bundle, owner, "open-lesson", title="Open")
    await add_lesson(app, bundle, owner, "secret-lesson", visibility=PRIVATE, title="Secret")
    await add_lesson(app, bundle, owner, "old-lesson", title="Old", archived=True)
    await add_lesson(app, bundle, owner, "bad-lesson", title="Bad", moderation_state=BLOCKED)
    await add_course(app, bundle, owner, "open-course", PUBLIC)
    await add_course(app, bundle, owner, "secret-course", PRIVATE)

    items = (await catalog(client, auth))["items"]
    assert [(item["kind"], item["id"]) for item in items] == [
        ("course", COURSE),  # the official course leads
        ("course", own("open-course")),
        ("lesson", alone("open-lesson")),
    ] or [(item["kind"], item["id"]) for item in items] == [
        ("course", COURSE),
        ("lesson", alone("open-lesson")),
        ("course", own("open-course")),
    ]
    lesson = next(item for item in items if item["id"] == alone("open-lesson"))
    assert lesson["title"] == "Open (en)" and "estimatedMinutes" not in lesson
    assert lesson["author"] == {
        "id": str(owner),
        "name": "Anna",
        "handle": TEACHER,
        "official": False,
    }
    assert lesson["locales"] == ["en", "ru"] and lesson["lessonCount"] is None

    # The author sees the same hub as everyone: what is private is found in their own lists.
    mine = (await catalog(client, teacher[0]))["items"]
    assert {item["id"] for item in mine} == {COURSE, own("open-course"), alone("open-lesson")}


async def test_the_hub_can_be_searched_and_paged(
    app: FastAPI,
    client: httpx.AsyncClient,
    auth: Headers,
    teacher: tuple[Headers, uuid.UUID],
    bundle: ContentBundle,
) -> None:
    for index in range(5):
        await add_lesson(app, bundle, teacher[1], f"lesson-{index}", title=f"Chords {index}")

    found = await catalog(client, auth, q="CHORDS 3")
    assert [item["id"] for item in found["items"]] == [alone("lesson-3")]
    # Titles are searched in every language, whatever language is shown.
    assert [item["id"] for item in (await catalog(client, auth, q="сольфеджио"))["items"]] == [
        COURSE
    ]
    assert (await catalog(client, auth, q="no such thing"))["items"] == []
    # A wildcard in the query is a character, not a pattern.
    assert (await catalog(client, auth, q="%"))["items"] == []

    first = await catalog(client, auth, limit=4)
    assert len(first["items"]) == 4 and first["nextCursor"] == "4"
    second = await catalog(client, auth, limit=4, cursor=first["nextCursor"])
    assert len(second["items"]) == 2 and second["nextCursor"] is None
    ids = [item["id"] for item in first["items"] + second["items"]]
    assert len(set(ids)) == 6 and ids[0] == COURSE


# ------------------------------------------------------------------- private and public


async def test_a_private_course_does_not_exist_for_anyone_but_its_author(
    app: FastAPI,
    client: httpx.AsyncClient,
    auth: Headers,
    root: Headers,
    teacher: tuple[Headers, uuid.UUID],
    bundle: ContentBundle,
) -> None:
    headers, owner = teacher
    await add_course(app, bundle, owner, "secret-course", PRIVATE)
    url = f"{API}/content/{own('secret-course')}"

    mine = await client.get(url, headers=headers)
    assert mine.status_code == 200
    assert mine.json()["visibility"] == "private" and mine.json()["canEdit"] is True
    assert mine.json()["author"]["official"] is False

    # A learner, and even root: the same answer as for an id that names nothing.
    for other in (auth, root):
        refused = await client.get(url, headers=other)
        assert refused.status_code == 404
        assert (
            refused.json()
            == (await client.get(f"{API}/content/{own('nope')}", headers=other)).json()
        )
        progress = await client.get(f"{API}/progress/{own('secret-course')}", headers=other)
        assert progress.status_code == 404


async def test_a_blocked_course_is_closed_to_learners_but_not_to_its_author(
    app: FastAPI, client: httpx.AsyncClient, auth: Headers, author: Headers
) -> None:
    database: Database = app.state.db
    async with database.session_factory() as session, session.begin():
        await session.execute(update(CourseRow).values(moderation_state=BLOCKED))

    assert (await client.get(f"{API}/content/{COURSE}", headers=auth)).status_code == 404
    assert (await client.get(f"{API}/content/{LESSON_1}", headers=auth)).status_code == 404
    started = await client.post(
        f"{API}/attempts", headers=auth, json={"kind": "lesson_test", "targetId": LESSON_1}
    )
    assert started.status_code == 404
    assert (await catalog(client, auth))["items"] == []

    assert (await client.get(f"{API}/content/{COURSE}", headers=author)).status_code == 200


async def test_an_open_attempt_outlives_access_to_its_content(
    app: FastAPI, client: httpx.AsyncClient, auth: Headers
) -> None:
    attempt = (
        await client.post(
            f"{API}/attempts", headers=auth, json={"kind": "lesson_test", "targetId": LESSON_1}
        )
    ).json()
    database: Database = app.state.db
    async with database.session_factory() as session, session.begin():
        await session.execute(update(CourseRow).values(visibility=PRIVATE))

    # What was dealt stays the learner's: it can be read, answered and finished.
    kept = await client.get(f"{API}/attempts/{attempt['id']}", headers=auth)
    assert kept.status_code == 200 and kept.json()["items"] == attempt["items"]
    answered = await client.post(
        f"{API}/attempts/{attempt['id']}/answers",
        headers=auth,
        json={"itemIndex": 0, "answer": await solution_for(app, attempt["id"], 0)},
    )
    assert answered.status_code == 200
    finished = await client.post(f"{API}/attempts/{attempt['id']}/finish", headers=auth)
    assert finished.status_code == 200 and finished.json()["status"] == "finished"
    # A new one cannot be started.
    again = await client.post(
        f"{API}/attempts", headers=auth, json={"kind": "lesson_test", "targetId": LESSON_1}
    )
    assert again.status_code == 404


# ------------------------------------------------------------- lessons that stand alone


async def test_a_standalone_lesson_is_served_and_open_at_once(
    app: FastAPI,
    client: httpx.AsyncClient,
    auth: Headers,
    teacher: tuple[Headers, uuid.UUID],
    bundle: ContentBundle,
) -> None:
    await add_lesson(app, bundle, teacher[1], "open-lesson", title="Open")
    lesson = (await client.get(f"{API}/content/{alone('open-lesson')}", headers=auth)).json()
    assert (lesson["courseId"], lesson["topicId"]) == (None, None)
    steps = len(bundle.lessons["notes-on-the-staff"].steps)
    assert lesson["title"] == "Open (en)" and len(lesson["steps"]) == steps
    russian = await client.get(
        f"{API}/content/{alone('open-lesson')}", headers=auth, params={"lang": "ru"}
    )
    assert russian.json()["title"] == "Open (ru)"
    # A language the lesson does not have: its own main one.
    chinese = await client.get(
        f"{API}/content/{alone('open-lesson')}", headers=auth, params={"lang": "zh"}
    )
    assert chinese.json()["title"] == "Open (en)"

    # Nothing has to be passed first: there is no course order to wait for.
    progress = (await client.get(f"{API}/progress/{alone('open-lesson')}", headers=auth)).json()
    assert progress == {"status": "not_started", "unlocked": True, "lastStep": 0, "bestScore": None}
    moved = await client.put(
        f"{API}/progress/{alone('open-lesson')}/position", headers=auth, json={"stepIndex": 3}
    )
    assert moved.status_code == 204
    progress = (await client.get(f"{API}/progress/{alone('open-lesson')}", headers=auth)).json()
    assert (progress["status"], progress["lastStep"]) == ("in_progress", 3)


async def test_a_standalone_lesson_is_practised_and_tested_like_any_other(
    app: FastAPI,
    client: httpx.AsyncClient,
    auth: Headers,
    teacher: tuple[Headers, uuid.UUID],
    bundle: ContentBundle,
) -> None:
    await add_lesson(app, bundle, teacher[1], "open-lesson")
    practice = await client.post(
        f"{API}/attempts",
        headers=auth,
        json={"kind": "practice", "targetId": f"{alone('open-lesson')}/g-line-question"},
    )
    assert practice.status_code == 200
    prompt = practice.json()["items"][0]["exercise"]["prompt"]["text"]
    assert prompt.startswith("In the treble clef")  # its own texts, in the account's language

    attempt = (
        await client.post(
            f"{API}/attempts",
            headers=auth,
            json={"kind": "lesson_test", "targetId": alone("open-lesson")},
        )
    ).json()
    for item in attempt["items"]:
        answered = await client.post(
            f"{API}/attempts/{attempt['id']}/answers",
            headers=auth,
            json={
                "itemIndex": item["index"],
                "answer": await solution_for(app, attempt["id"], item["index"]),
            },
        )
        assert answered.status_code == 200, answered.text
    finished = (await client.post(f"{API}/attempts/{attempt['id']}/finish", headers=auth)).json()
    assert finished["passed"] is True

    progress = (await client.get(f"{API}/progress/{alone('open-lesson')}", headers=auth)).json()
    assert (progress["status"], progress["bestScore"]) == ("completed", 1.0)
    # There is no topic check outside a course.
    check = await client.post(
        f"{API}/attempts",
        headers=auth,
        json={"kind": "topic_check", "targetId": alone("open-lesson")},
    )
    assert check.status_code == 404


async def test_a_private_standalone_lesson_is_its_authors_alone(
    app: FastAPI,
    client: httpx.AsyncClient,
    auth: Headers,
    teacher: tuple[Headers, uuid.UUID],
    bundle: ContentBundle,
) -> None:
    headers, owner = teacher
    await add_lesson(app, bundle, owner, "secret-lesson", visibility=PRIVATE)
    secret = alone("secret-lesson")
    for path in (f"/content/{secret}", f"/progress/{secret}"):
        assert (await client.get(f"{API}{path}", headers=headers)).status_code == 200
        assert (await client.get(f"{API}{path}", headers=auth)).status_code == 404
    target = {"kind": "lesson_test", "targetId": alone("secret-lesson")}
    assert (await client.post(f"{API}/attempts", headers=auth, json=target)).status_code == 404
    assert (await client.post(f"{API}/attempts", headers=headers, json=target)).status_code == 200


# ----------------------------------------------------------------- attempts and courses


async def test_an_attempt_remembers_what_it_belongs_to(
    app: FastAPI,
    client: httpx.AsyncClient,
    auth: Headers,
    teacher: tuple[Headers, uuid.UUID],
    bundle: ContentBundle,
) -> None:
    await add_lesson(app, bundle, teacher[1], "open-lesson")
    for target in (LESSON_1, alone("open-lesson")):
        started = await client.post(
            f"{API}/attempts", headers=auth, json={"kind": "lesson_test", "targetId": target}
        )
        assert started.status_code == 200
    database: Database = app.state.db
    async with database.session_factory() as session:
        learner = await user_id(app, LEARNER_EMAIL)
        rows = await session.execute(
            select(Attempt.target_id, Attempt.root_kind, Attempt.root_id).where(
                Attempt.user_id == learner
            )
        )
        assert set(rows.all()) == {
            (LESSON_1, "course", COURSE),  # a lesson of a course belongs to the course
            (alone("open-lesson"), "lesson", alone("open-lesson")),
        }


async def test_progress_is_kept_per_course(
    app: FastAPI,
    client: httpx.AsyncClient,
    auth: Headers,
    teacher: tuple[Headers, uuid.UUID],
    bundle: ContentBundle,
) -> None:
    await add_course(app, bundle, teacher[1], "open-course", PUBLIC)
    official = (await client.get(f"{API}/progress/{COURSE}", headers=auth)).json()
    assert set(official["lessons"]) == {f"{COURSE}/{slug}" for slug in bundle.lessons}
    assert set(official["topics"]) == {f"{COURSE}/{slug}" for slug in bundle.topics}

    other = (await client.get(f"{API}/progress/{own('open-course')}", headers=auth)).json()
    assert other == {"lessons": {}, "topics": {}}  # its only topic is hidden from learners
    # Its author sees what is hidden, unlocked.
    mine = (await client.get(f"{API}/progress/{own('open-course')}", headers=teacher[0])).json()
    assert mine["topics"][f"{own('open-course')}/open-course-topic"]["unlocked"] is True
