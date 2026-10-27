"""The studio: teachers creating, editing and publishing their own courses and lessons."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.content.repository import ContentBundle
from app.core.config import Settings
from tests.conftest import COURSE, OFFICIAL_HANDLE, new_client, register, titled

pytestmark = pytest.mark.db

API = "/api/v1"
STUDIO = f"{API}/authoring"
# The teacher of these tests registers with the handle "teacher": everything they
# make is at an address that starts with it, and ends with a name made from a title.
MY_COURSE = "teacher/my-course"
MY_LESSON = "teacher/-/my-lesson"
EDITOR = f"{STUDIO}/{MY_COURSE}"
ALONE = f"{STUDIO}/teacher/-/lessons/my-lesson"
Headers = dict[str, str]


def write(node: Any, languages: tuple[str, ...] | None = None) -> Any:
    """Fill every empty text of a template, as an author would."""
    if isinstance(node, dict):
        if "$t" in node:
            return {
                "$t": {
                    locale: f"Text ({locale})"
                    for locale in node["$t"]
                    if languages is None or locale in languages
                }
            }
        return {key: write(value, languages) for key, value in node.items()}
    return [write(item, languages) for item in node] if isinstance(node, list) else node


def named(draft: dict[str, Any], name: str, locale: str = "en") -> dict[str, Any]:
    """Title a draft so that the application names it `name`."""
    draft["title"]["$t"][locale] = titled(name)
    return draft


async def templates(client: httpx.AsyncClient, headers: Headers, *locales: str) -> dict[str, Any]:
    response = await client.get(
        f"{STUDIO}/templates", headers=headers, params={"locales": list(locales)}
    )
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def new_course(
    client: httpx.AsyncClient, headers: Headers, **overrides: Any
) -> httpx.Response:
    body = {
        "locales": ["en", "ru"],
        "defaultLocale": "en",
        "title": {"en": "My course", "ru": "Мой курс"},
        **overrides,
    }
    return await client.post(f"{STUDIO}/courses", headers=headers, json=body)


async def new_lesson(
    client: httpx.AsyncClient,
    headers: Headers,
    name: str = "my-lesson",
    *,
    locales: tuple[str, ...] = ("en", "ru"),
    **params: str,
) -> httpx.Response:
    draft = named(write((await templates(client, headers, *locales))["lesson"]), name, locales[0])
    return await client.post(
        f"{STUDIO}/lessons",
        headers=headers,
        params=params,
        json={"locales": list(locales), "defaultLocale": locales[0], "lesson": draft},
    )


async def new_topic(
    client: httpx.AsyncClient, headers: Headers, name: str = "my-topic", editor: str = EDITOR
) -> httpx.Response:
    draft = named(write((await templates(client, headers, "en", "ru"))["topic"]), name)
    return await client.post(f"{editor}/topics", headers=headers, json={"topic": draft})


async def new_course_lesson(
    client: httpx.AsyncClient,
    headers: Headers,
    name: str,
    *,
    topic: str = "my-topic",
    editor: str = EDITOR,
    **fields: Any,
) -> httpx.Response:
    draft = named(write((await templates(client, headers, "en", "ru"))["lesson"]), name)
    return await client.post(
        f"{editor}/lessons", headers=headers, json={"topicId": topic, "lesson": {**draft, **fields}}
    )


async def hub(client: httpx.AsyncClient, headers: Headers) -> set[str]:
    page = (await client.get(f"{API}/catalog", headers=headers)).json()
    return {item["id"] for item in page["items"]}


async def studio(client: httpx.AsyncClient, headers: Headers) -> dict[str, Any]:
    body: dict[str, Any] = (await client.get(STUDIO, headers=headers)).json()
    return body


@pytest.fixture
async def teacher(app: FastAPI, client: httpx.AsyncClient) -> Headers:
    async with new_client(app) as browser:
        return await register(browser, "teacher@example.com", role="teacher")


@pytest.fixture
async def colleague(app: FastAPI, client: httpx.AsyncClient) -> Headers:
    async with new_client(app) as browser:
        return await register(browser, "colleague@example.com", role="teacher")


# -------------------------------------------------------------------------- the list


async def test_a_new_teacher_has_an_empty_studio(
    client: httpx.AsyncClient, teacher: Headers
) -> None:
    assert await studio(client, teacher) == {
        "courses": [],
        "lessons": [],
        "languages": ["en", "ru", "zh"],
        "maxCourses": 50,
        "maxLessons": 1000,
    }


async def test_the_official_course_is_in_the_studio_of_the_official_account(
    client: httpx.AsyncClient, author: Headers, teacher: Headers, bundle: ContentBundle
) -> None:
    [course] = (await studio(client, author))["courses"]
    assert (course["id"], course["kind"]) == (COURSE, "course")
    assert course["title"]["ru"] == "Сольфеджио: основы"
    assert course["publication"] == {
        "visibility": "public",
        "archived": False,
        "moderationState": "ok",
        "moderationNote": None,
    }
    assert (course["topicCount"], course["lessonCount"]) == (
        len(bundle.topics),
        len(bundle.lessons),
    )
    # A studio shows what its owner made, not what is public.
    assert (await studio(client, teacher))["courses"] == []


# --------------------------------------------------------------------------- a course


async def test_a_teacher_creates_a_course_fills_it_and_publishes_it(
    client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    created = await new_course(client, teacher)
    # Its address: the author's handle, and a name made from the title.
    assert created.status_code == 201 and created.json() == {"id": MY_COURSE}

    tree = (await client.get(EDITOR, headers=teacher)).json()
    assert (tree["id"], tree["locales"], tree["defaultLocale"]) == (MY_COURSE, ["en", "ru"], "en")
    assert tree["topics"] == []
    # Nobody sees it until its author says so.
    assert tree["publication"]["visibility"] == "private"
    assert MY_COURSE not in await hub(client, auth)
    assert (await client.get(f"{API}/content/{MY_COURSE}", headers=auth)).status_code == 404

    # A topic, then a lesson in it, from the templates for the course's languages.
    saved = await new_topic(client, teacher)
    assert saved.status_code == 200, saved.text
    assert saved.json()["id"] == f"{MY_COURSE}/my-topic"
    saved = await new_course_lesson(client, teacher, "my-first-lesson", retired=False)
    assert saved.status_code == 200, saved.text
    assert saved.json()["id"] == f"{MY_COURSE}/my-first-lesson"
    # The topic is shown to learners once it has a lesson to show.
    draft = (await client.get(f"{EDITOR}/topics/my-topic", headers=teacher)).json()
    assert draft["topic"]["id"] == "my-topic" and draft["topic"]["lessons"] == ["my-first-lesson"]
    draft["topic"]["retired"] = False
    shown = await client.put(
        f"{EDITOR}/topics/my-topic",
        headers=teacher,
        json={"baseRevision": draft["revision"], "topic": draft["topic"]},
    )
    assert shown.status_code == 200, shown.text

    published = await client.put(
        f"{EDITOR}/publication", headers=teacher, json={"visibility": "public"}
    )
    assert published.json() == {
        "visibility": "public",
        "archived": False,
        "moderationState": "ok",
        "moderationNote": None,
    }
    assert MY_COURSE in await hub(client, auth)
    served = (await client.get(f"{API}/content/{MY_COURSE}", headers=auth)).json()
    assert served["title"] == "My course"
    assert (served["author"]["name"], served["author"]["handle"]) == ("Anna", "teacher")
    lesson = f"{MY_COURSE}/my-first-lesson"
    assert [entry["id"] for entry in served["topics"][0]["lessons"]] == [lesson]
    assert (await client.get(f"{API}/content/{lesson}", headers=auth)).status_code == 200
    # A learner can take it: the first lesson of a course is open.
    started = await client.post(
        f"{API}/attempts", headers=auth, json={"kind": "lesson_test", "targetId": lesson}
    )
    assert started.status_code == 200, started.text

    [mine] = (await studio(client, teacher))["courses"]
    assert (mine["id"], mine["topicCount"], mine["lessonCount"]) == (MY_COURSE, 1, 1)
    assert mine["title"] == {"en": "My course", "ru": "Мой курс"}


async def test_a_course_can_be_withdrawn_and_brought_back(
    client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    await new_course(client, teacher)
    url = f"{EDITOR}/publication"
    await client.put(url, headers=teacher, json={"visibility": "public"})
    assert MY_COURSE in await hub(client, auth)

    archived = await client.put(url, headers=teacher, json={"archived": True})
    # Only what was given changed.
    assert archived.json() == {
        "visibility": "public",
        "archived": True,
        "moderationState": "ok",
        "moderationNote": None,
    }
    assert MY_COURSE not in await hub(client, auth)
    assert (await client.get(f"{API}/content/{MY_COURSE}", headers=auth)).status_code == 404
    assert (await client.get(f"{API}/content/{MY_COURSE}", headers=teacher)).status_code == 200

    await client.put(url, headers=teacher, json={"archived": False})
    assert MY_COURSE in await hub(client, auth)
    assert (
        await client.put(url, headers=teacher, json={"visibility": "secret"})
    ).status_code == 422


@pytest.mark.parametrize(
    ("overrides", "problem"),
    [
        ({"locales": ["en", "xx"]}, "no glossary for xx"),
        ({"defaultLocale": "zh"}, "the default language must be one of the languages"),
        ({"locales": ["en", "en"]}, "a language is listed twice"),
        ({"title": {"ru": "Только по-русски"}}, "missing translation for 'title'"),
        ({"title": {"en": "   "}}, "missing translation for 'title'"),
    ],
)
async def test_a_course_that_would_not_validate_is_not_created(
    client: httpx.AsyncClient, teacher: Headers, overrides: dict[str, Any], problem: str
) -> None:
    refused = await new_course(client, teacher, **overrides)
    assert refused.status_code == 422, refused.text
    assert refused.json()["error"]["code"] == "content_invalid"
    assert problem in str(refused.json()["error"]["details"]["problems"])
    assert (await studio(client, teacher))["courses"] == []


async def test_a_translation_may_wait_but_the_main_language_may_not(
    client: httpx.AsyncClient, teacher: Headers
) -> None:
    created = await new_course(client, teacher, title={"en": "English only"})
    assert created.status_code == 201 and created.json() == {"id": "teacher/english-only"}
    [course] = (await studio(client, teacher))["courses"]
    assert course["title"] == {"en": "English only"}


async def test_nobody_types_an_identifier(client: httpx.AsyncClient, teacher: Headers) -> None:
    """Courses, topics and lessons used to be created under an id their author typed.
    There is no such field now, and none is accepted in its place."""
    with_id = await client.post(
        f"{STUDIO}/courses",
        headers=teacher,
        json={
            "id": "typed-by-hand",
            "locales": ["en"],
            "defaultLocale": "en",
            "title": {"en": "My course"},
        },
    )
    assert with_id.status_code == 422
    assert with_id.json()["error"]["details"][0]["loc"] == ["body", "id"]

    assert (await new_course(client, teacher)).json() == {"id": MY_COURSE}
    # Saving onto a name that does not exist creates nothing: there is POST for that.
    starts = await templates(client, teacher, "en", "ru")
    for kind in ("topic", "lesson"):
        url = f"{EDITOR}/{kind}s/typed-by-hand"
        document = {**write(starts[kind]), "id": "typed-by-hand"}
        for body in ({kind: document}, {kind: document, "baseRevision": "0" * 16}):
            refused = await client.put(url, headers=teacher, json=body)
            assert refused.status_code in (404, 422), (kind, body.keys())
        assert (await client.get(url, headers=teacher)).status_code == 404
    lesson = {**write(starts["lesson"]), "id": "typed-by-hand"}
    alone = f"{STUDIO}/teacher/-/lessons/typed-by-hand"
    refused = await client.put(alone, headers=teacher, json={"lesson": lesson})
    assert refused.status_code in (404, 422)
    assert (await client.get(alone, headers=teacher)).status_code == 404
    # What the draft says its id is does not name it either.
    created = await client.post(
        f"{STUDIO}/lessons",
        headers=teacher,
        json={"locales": ["en", "ru"], "defaultLocale": "en", "lesson": named(lesson, "triads")},
    )
    assert created.json()["id"] == "teacher/-/triads"
    opened = (await client.get(f"{STUDIO}/teacher/-/lessons/triads", headers=teacher)).json()
    assert opened["lesson"]["id"] == "triads"


async def test_names_belong_to_their_author_and_to_their_course(
    client: httpx.AsyncClient, teacher: Headers, colleague: Headers, auth: Headers
) -> None:
    """Two authors can call a course the same, and two courses a lesson the same.
    Names used to be shared by the whole installation: the second author was told
    the id was taken, which also told them that the first one's course existed."""
    assert (await new_course(client, teacher)).json() == {"id": MY_COURSE}
    theirs = await new_course(client, colleague)
    assert theirs.status_code == 201 and theirs.json() == {"id": "colleague/my-course"}
    # The same author making another course of the same title: it is numbered.
    assert (await new_course(client, teacher)).json() == {"id": "teacher/my-course-2"}
    assert (await new_course(client, teacher)).json() == {"id": "teacher/my-course-3"}

    # A lesson named like one of the official course, in a topic named like its topic.
    for editor in (EDITOR, f"{STUDIO}/colleague/my-course"):
        headers = teacher if editor == EDITOR else colleague
        topic = await new_topic(client, headers, "notation-basics", editor)
        assert topic.status_code == 200, topic.text
        lesson = await new_course_lesson(
            client, headers, "notes-on-the-staff", topic="notation-basics", editor=editor
        )
        assert lesson.status_code == 200, lesson.text
    mine = (await client.get(f"{EDITOR}/lessons/notes-on-the-staff", headers=teacher)).json()
    assert mine["lesson"]["title"]["$t"]["en"] == "Notes on the staff"
    assert mine["lesson"]["title"]["$t"]["ru"] == "Text (ru)"
    # Each is its own: the official lesson is what it was, and so is the colleague's.
    official = await client.get(f"{API}/content/{COURSE}/notes-on-the-staff", headers=auth)
    assert official.json()["title"] == "Notes on the staff"
    assert len(official.json()["steps"]) > len(mine["lesson"]["steps"])
    assert (
        await client.get(
            f"{STUDIO}/colleague/my-course/lessons/notes-on-the-staff", headers=teacher
        )
    ).status_code == 404

    # And a lesson that stands alone can be named like a course, or like a lesson of one.
    for name in ("my-course", "notes-on-the-staff"):
        created = await new_lesson(client, teacher, name)
        assert created.status_code == 200 and created.json()["id"] == f"teacher/-/{name}"
    again = await new_lesson(client, teacher, "notes-on-the-staff")
    assert again.json()["id"] == "teacher/-/notes-on-the-staff-2"


async def test_nobody_but_the_author_edits_a_course(
    client: httpx.AsyncClient,
    teacher: Headers,
    colleague: Headers,
    root: Headers,
    settings: Settings,
) -> None:
    await new_course(client, teacher)
    publication = {"visibility": "public"}

    # Private: for another teacher it does not exist.
    for method, url, body in [
        ("GET", EDITOR, None),
        ("GET", f"{EDITOR}/course", None),
        ("PUT", f"{EDITOR}/course", {}),
        ("PUT", f"{EDITOR}/publication", publication),
        ("POST", f"{EDITOR}/topics", {}),
        ("POST", f"{EDITOR}/lessons", {}),
    ]:
        refused = await client.request(method, url, headers=colleague, json=body)
        assert refused.status_code == 404, (method, url)
        assert refused.json()["error"]["code"] == "course_not_found"

    # Public: they can read it as a learner would, and still not touch it.
    await client.put(f"{EDITOR}/publication", headers=teacher, json=publication)
    assert (await client.get(f"{API}/content/{MY_COURSE}", headers=colleague)).status_code == 200
    for method, url, body in [
        ("GET", EDITOR, None),
        ("PUT", f"{EDITOR}/publication", {"archived": True}),
        ("POST", f"{EDITOR}/topics", {}),
    ]:
        refused = await client.request(method, url, headers=colleague, json=body)
        assert refused.status_code == 403, (method, url)
        assert refused.json()["error"]["code"] == "author_required"
    # Their own handle in the address does not make it theirs: it is another address.
    assert (await client.get(f"{STUDIO}/colleague/my-course", headers=colleague)).status_code == 404

    # Root holds every permission there is, and editing the work of others is not one.
    assert (await client.get(EDITOR, headers=root)).status_code == 403
    hide = await client.put(f"{EDITOR}/publication", headers=root, json={"archived": True})
    assert hide.status_code == 403
    assert (await studio(client, teacher))["courses"][0]["publication"]["archived"] is False


async def test_an_author_owns_a_limited_number_of_courses(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, settings: Settings
) -> None:
    app.state.settings = settings.model_copy(update={"authoring_max_courses": 2})
    try:
        assert (await new_course(client, teacher, title={"en": "One"})).status_code == 201
        assert (await new_course(client, teacher, title={"en": "Two"})).status_code == 201
        refused = await new_course(client, teacher, title={"en": "Three"})
    finally:
        app.state.settings = settings
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "limit_reached"
    assert refused.json()["error"]["details"] == {"limit": 2}


# ------------------------------------------------------------ a lesson that stands alone


async def test_a_teacher_writes_a_standalone_lesson_and_publishes_it(
    client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    created = await new_lesson(client, teacher)
    assert created.status_code == 200, created.text
    assert created.json()["saved"] is True and created.json()["problems"] == []
    # Where a course would be in its address there is "-".
    assert created.json()["id"] == MY_LESSON

    opened = (await client.get(ALONE, headers=teacher)).json()
    assert (opened["id"], opened["locales"], opened["defaultLocale"]) == (
        MY_LESSON,
        ["en", "ru"],
        "en",
    )
    assert opened["publication"]["visibility"] == "private"
    assert opened["lesson"]["title"]["$t"] == {"en": "My lesson", "ru": "Text (ru)"}
    assert opened["revision"] == created.json()["revision"]
    [mine] = (await studio(client, teacher))["lessons"]
    assert (mine["id"], mine["kind"], mine["title"]["ru"]) == (MY_LESSON, "lesson", "Text (ru)")

    # Private: a learner neither finds nor opens it.
    assert MY_LESSON not in await hub(client, auth)
    assert (await client.get(f"{API}/content/{MY_LESSON}", headers=auth)).status_code == 404

    # A new title does not move it: the address is made once, when it is created.
    opened["lesson"]["title"]["$t"]["en"] = "Triads"
    saved = await client.put(
        ALONE,
        headers=teacher,
        json={"baseRevision": opened["revision"], "lesson": opened["lesson"]},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["id"] == MY_LESSON
    published = await client.put(
        f"{ALONE}/publication", headers=teacher, json={"visibility": "public"}
    )
    assert published.json()["visibility"] == "public"

    assert MY_LESSON in await hub(client, auth)
    served = (await client.get(f"{API}/content/{MY_LESSON}", headers=auth)).json()
    assert (served["id"], served["title"]) == (MY_LESSON, "Triads")
    assert (served["courseId"], served["canEdit"]) == (None, False)
    assert (await client.get(f"{API}/content/{MY_LESSON}", headers=teacher)).json()["canEdit"]
    started = await client.post(
        f"{API}/attempts", headers=auth, json={"kind": "lesson_test", "targetId": MY_LESSON}
    )
    assert started.status_code == 200, started.text


async def test_a_dry_run_checks_a_standalone_lesson_without_saving(
    client: httpx.AsyncClient, teacher: Headers
) -> None:
    checked = await new_lesson(client, teacher, dryRun="true")
    assert checked.status_code == 200 and checked.json()["saved"] is False
    # It says what the address would be, and does not take it.
    assert checked.json()["id"] == MY_LESSON
    assert (await client.get(ALONE, headers=teacher)).status_code == 404
    assert (await studio(client, teacher))["lessons"] == []
    assert (await new_lesson(client, teacher)).json()["id"] == MY_LESSON


async def test_a_standalone_lesson_is_checked_like_any_lesson(
    client: httpx.AsyncClient, teacher: Headers
) -> None:
    starts = await templates(client, teacher, "en", "ru")

    async def save(lesson: dict[str, Any], **extra: Any) -> httpx.Response:
        body = {"locales": ["en", "ru"], "defaultLocale": "en", "lesson": lesson, **extra}
        # Checked only: nothing here is meant to be stored.
        return await client.post(
            f"{STUDIO}/lessons", headers=teacher, json=body, params={"dryRun": "true"}
        )

    def problems(response: httpx.Response) -> str:
        assert response.status_code == 422, response.text
        assert response.json()["error"]["code"] == "content_invalid"
        return str(response.json()["error"]["details"]["problems"])

    # The main language is required; a translation may wait, with a warning.
    only_russian = write(starts["lesson"], languages=("ru",))
    assert "missing translation for" in problems(await save(only_russian))
    only_english = write(starts["lesson"], languages=("en",))
    waiting = await save(only_english)
    assert waiting.status_code == 200
    assert {problem["severity"] for problem in waiting.json()["problems"]} == {"warning"}

    lesson = write(starts["lesson"])
    assert "no glossary for xx" in problems(await save(lesson, locales=["en", "xx"]))
    assert "default language" in problems(await save(lesson, defaultLocale="zh"))
    without_languages = await save(lesson, locales=[], defaultLocale="")
    assert without_languages.status_code == 422

    broken = write(starts["lesson"])
    broken["steps"][0]["blocks"][0]["text"]["$t"]["en"] = "An interval {{interval:zz}}"
    assert "interval" in problems(await save(broken))
    unanswerable = write(starts["lesson"])
    unanswerable["test"]["items"] = [{"exercise": {**starts["exercises"]["theory-choice"]}}]
    unanswerable = write(unanswerable)
    unanswerable["test"]["items"][0]["exercise"]["solution"] = {"correct": ["nope"]}
    assert problems(await save(unanswerable))

    # Once it exists its name is fixed: an edit that renames it is refused.
    assert (await new_lesson(client, teacher)).status_code == 200
    opened = (await client.get(ALONE, headers=teacher)).json()
    renamed = await client.put(
        ALONE,
        headers=teacher,
        params={"dryRun": "true"},
        json={"baseRevision": opened["revision"], "lesson": {**opened["lesson"], "id": "other"}},
    )
    assert "`id` cannot be changed" in problems(renamed)


async def test_the_languages_of_a_lesson_are_fixed_once_it_exists(
    client: httpx.AsyncClient, teacher: Headers
) -> None:
    # A Russian title: the name is its transliteration.
    created = await new_lesson(client, teacher, "мой-урок", locales=("ru",))
    assert created.json()["id"] == "teacher/-/moy-urok"
    url = f"{STUDIO}/teacher/-/lessons/moy-urok"
    opened = (await client.get(url, headers=teacher)).json()
    assert (opened["locales"], opened["defaultLocale"]) == (["ru"], "ru")
    # Languages are not something an edit carries.
    changed = await client.put(
        url,
        headers=teacher,
        json={
            "baseRevision": opened["revision"],
            "locales": ["en", "ru", "zh"],
            "defaultLocale": "zh",
            "lesson": opened["lesson"],
        },
    )
    assert changed.status_code == 422
    saved = await client.put(
        url, headers=teacher, json={"baseRevision": opened["revision"], "lesson": opened["lesson"]}
    )
    assert saved.status_code == 200
    again = (await client.get(url, headers=teacher)).json()
    assert (again["locales"], again["defaultLocale"]) == (["ru"], "ru")
    # It is served in its own language whatever is asked for.
    served = await client.get(
        f"{API}/content/teacher/-/moy-urok", headers=teacher, params={"lang": "en"}
    )
    assert served.json()["title"] == "Мой урок"


async def test_two_edits_of_one_lesson_do_not_overwrite_each_other(
    client: httpx.AsyncClient, teacher: Headers
) -> None:
    await new_lesson(client, teacher)
    mine = (await client.get(ALONE, headers=teacher)).json()
    theirs = (await client.get(ALONE, headers=teacher)).json()
    theirs["lesson"]["title"]["$t"]["en"] = "Theirs"
    first = await client.put(
        ALONE,
        headers=teacher,
        json={"baseRevision": theirs["revision"], "lesson": theirs["lesson"]},
    )
    assert first.status_code == 200
    mine["lesson"]["title"]["$t"]["en"] = "Mine"
    second = await client.put(
        ALONE, headers=teacher, json={"baseRevision": mine["revision"], "lesson": mine["lesson"]}
    )
    assert second.status_code == 409 and second.json()["error"]["code"] == "content_changed"
    assert (await client.get(ALONE, headers=teacher)).json()["lesson"]["title"]["$t"][
        "en"
    ] == "Theirs"


async def test_nobody_but_the_author_edits_a_standalone_lesson(
    client: httpx.AsyncClient, teacher: Headers, colleague: Headers
) -> None:
    await new_lesson(client, teacher)
    mine = (await client.get(ALONE, headers=teacher)).json()
    edit = {"baseRevision": mine["revision"], "lesson": mine["lesson"]}

    assert (await client.get(ALONE, headers=colleague)).status_code == 404
    assert (await client.put(ALONE, headers=colleague, json=edit)).status_code == 404
    hide = await client.put(f"{ALONE}/publication", headers=colleague, json={"archived": True})
    assert hide.status_code == 404
    # A lesson of the same title by someone else is theirs, at their own address.
    theirs = await new_lesson(client, colleague)
    assert theirs.status_code == 200 and theirs.json()["id"] == "colleague/-/my-lesson"

    await client.put(f"{ALONE}/publication", headers=teacher, json={"visibility": "public"})
    assert (await client.get(ALONE, headers=colleague)).status_code == 403
    assert (await client.put(ALONE, headers=colleague, json=edit)).status_code == 403
    assert (await client.get(ALONE, headers=teacher)).json()["lesson"] == mine["lesson"]


async def test_a_lesson_of_a_course_is_edited_through_its_course(
    client: httpx.AsyncClient, author: Headers
) -> None:
    url = f"{STUDIO}/{OFFICIAL_HANDLE}/-/lessons/notes-on-the-staff"
    assert (await client.get(url, headers=author)).status_code == 404
    hide = await client.put(f"{url}/publication", headers=author, json={"archived": True})
    assert hide.status_code == 404
    through_course = await client.get(
        f"{STUDIO}/{COURSE}/lessons/notes-on-the-staff", headers=author
    )
    assert through_course.status_code == 200
    # "-" is where a course would be, and is not the name of one.
    for path in (
        f"{OFFICIAL_HANDLE}/-",
        f"{OFFICIAL_HANDLE}/-/course",
        f"{OFFICIAL_HANDLE}/-/topics",
    ):
        assert (await client.get(f"{STUDIO}/{path}", headers=author)).status_code in (404, 405, 422)


async def test_an_author_owns_a_limited_number_of_lessons(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, settings: Settings
) -> None:
    app.state.settings = settings.model_copy(update={"authoring_max_lessons": 2})
    try:
        await new_course(client, teacher)
        await new_topic(client, teacher)
        # Lessons count wherever they live: one alone, one in a course.
        assert (await new_lesson(client, teacher, "alone")).status_code == 200
        in_course = await new_course_lesson(client, teacher, "in-course")
        assert in_course.status_code == 200, in_course.text
        for refused in (
            await new_lesson(client, teacher, "third"),
            await new_course_lesson(client, teacher, "fourth"),
        ):
            assert refused.status_code == 409
            assert refused.json()["error"]["code"] == "limit_reached"
        # Editing what exists is not creating.
        url = f"{STUDIO}/teacher/-/lessons/alone"
        opened = (await client.get(url, headers=teacher)).json()
        edited = await client.put(
            url,
            headers=teacher,
            json={"baseRevision": opened["revision"], "lesson": opened["lesson"]},
        )
        assert edited.status_code == 200
    finally:
        app.state.settings = settings


async def test_templates_come_in_the_languages_asked_for(
    client: httpx.AsyncClient, teacher: Headers
) -> None:
    both = await templates(client, teacher, "ru", "en")
    assert list(both["lesson"]["title"]["$t"]) == ["ru", "en"]
    # Languages the installation has no glossary for are left out; none asked means all.
    assert list((await templates(client, teacher, "en", "xx"))["lesson"]["title"]["$t"]) == ["en"]
    assert list((await templates(client, teacher))["lesson"]["title"]["$t"]) == ["en", "ru", "zh"]
