"""The studio: teachers creating, editing and publishing their own courses and lessons."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.core.config import Settings
from tests.conftest import new_client, register

pytestmark = pytest.mark.db

API = "/api/v1"
STUDIO = f"{API}/authoring"
OFFICIAL_COURSE = "solfeggio-basics"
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


async def templates(client: httpx.AsyncClient, headers: Headers, *locales: str) -> dict[str, Any]:
    response = await client.get(
        f"{STUDIO}/templates", headers=headers, params={"locales": list(locales)}
    )
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def new_course(
    client: httpx.AsyncClient, headers: Headers, key: str = "my-course", **overrides: Any
) -> httpx.Response:
    body = {
        "id": key,
        "locales": ["en", "ru"],
        "defaultLocale": "en",
        "title": {"en": "My course", "ru": "Мой курс"},
        **overrides,
    }
    return await client.post(f"{STUDIO}/courses", headers=headers, json=body)


async def new_lesson(
    client: httpx.AsyncClient,
    headers: Headers,
    key: str = "my-lesson",
    *,
    locales: tuple[str, ...] = ("en", "ru"),
    **params: str,
) -> httpx.Response:
    draft = write({**(await templates(client, headers, *locales))["lesson"], "id": key})
    return await client.put(
        f"{STUDIO}/lessons/{key}",
        headers=headers,
        params=params,
        json={"locales": list(locales), "defaultLocale": locales[0], "lesson": draft},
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
    client: httpx.AsyncClient, author: Headers, teacher: Headers
) -> None:
    [course] = (await studio(client, author))["courses"]
    assert (course["id"], course["kind"]) == (OFFICIAL_COURSE, "course")
    assert course["title"]["ru"] == "Сольфеджио: основы"
    assert course["publication"] == {
        "visibility": "public",
        "archived": False,
        "moderationState": "ok",
        "moderationNote": None,
    }
    assert (course["topicCount"], course["lessonCount"]) == (1, 2)
    # A studio shows what its owner made, not what is public.
    assert (await studio(client, teacher))["courses"] == []


# --------------------------------------------------------------------------- a course


async def test_a_teacher_creates_a_course_fills_it_and_publishes_it(
    client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    created = await new_course(client, teacher)
    assert created.status_code == 201 and created.json() == {"id": "my-course"}
    course = f"{STUDIO}/courses/my-course"

    tree = (await client.get(course, headers=teacher)).json()
    assert (tree["id"], tree["locales"], tree["defaultLocale"]) == ("my-course", ["en", "ru"], "en")
    assert tree["topics"] == []
    # Nobody sees it until its author says so.
    assert tree["publication"]["visibility"] == "private"
    assert "my-course" not in await hub(client, auth)
    assert (await client.get(f"{API}/content/courses/my-course", headers=auth)).status_code == 404

    # A topic, then a lesson in it, from the templates for the course's languages.
    starts = await templates(client, teacher, "en", "ru")
    topic = write({**starts["topic"], "id": "my-topic"})
    saved = await client.put(f"{course}/topics/my-topic", headers=teacher, json={"topic": topic})
    assert saved.status_code == 200, saved.text
    lesson = write({**starts["lesson"], "id": "my-first-lesson", "retired": False})
    saved = await client.put(
        f"{course}/lessons/my-first-lesson",
        headers=teacher,
        json={"topicId": "my-topic", "lesson": lesson},
    )
    assert saved.status_code == 200, saved.text
    # The topic is shown to learners once it has a lesson to show.
    draft = (await client.get(f"{course}/topics/my-topic", headers=teacher)).json()
    draft["topic"]["retired"] = False
    shown = await client.put(
        f"{course}/topics/my-topic",
        headers=teacher,
        json={"baseRevision": draft["revision"], "topic": draft["topic"]},
    )
    assert shown.status_code == 200, shown.text

    published = await client.put(
        f"{course}/publication", headers=teacher, json={"visibility": "public"}
    )
    assert published.json() == {
        "visibility": "public",
        "archived": False,
        "moderationState": "ok",
        "moderationNote": None,
    }
    assert "my-course" in await hub(client, auth)
    served = (await client.get(f"{API}/content/courses/my-course", headers=auth)).json()
    assert served["title"] == "My course" and served["author"]["name"] == "Anna"
    assert [lesson["id"] for lesson in served["topics"][0]["lessons"]] == ["my-first-lesson"]
    # A learner can take it: the first lesson of a course is open.
    started = await client.post(
        f"{API}/attempts",
        headers=auth,
        json={"kind": "lesson_test", "targetId": "my-first-lesson"},
    )
    assert started.status_code == 200, started.text

    [mine] = (await studio(client, teacher))["courses"]
    assert (mine["topicCount"], mine["lessonCount"]) == (1, 1)
    assert mine["title"] == {"en": "My course", "ru": "Мой курс"}


async def test_a_course_can_be_withdrawn_and_brought_back(
    client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    await new_course(client, teacher)
    url = f"{STUDIO}/courses/my-course/publication"
    await client.put(url, headers=teacher, json={"visibility": "public"})
    assert "my-course" in await hub(client, auth)

    archived = await client.put(url, headers=teacher, json={"archived": True})
    # Only what was given changed.
    assert archived.json() == {
        "visibility": "public",
        "archived": True,
        "moderationState": "ok",
        "moderationNote": None,
    }
    assert "my-course" not in await hub(client, auth)
    assert (await client.get(f"{API}/content/courses/my-course", headers=auth)).status_code == 404
    assert (
        await client.get(f"{API}/content/courses/my-course", headers=teacher)
    ).status_code == 200

    await client.put(url, headers=teacher, json={"archived": False})
    assert "my-course" in await hub(client, auth)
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
    assert created.status_code == 201
    [course] = (await studio(client, teacher))["courses"]
    assert course["title"] == {"en": "English only"}


async def test_ids_are_shared_by_everyone(
    client: httpx.AsyncClient, teacher: Headers, colleague: Headers
) -> None:
    assert (await new_course(client, teacher)).status_code == 201
    taken = await new_course(client, colleague)
    assert taken.status_code == 409 and taken.json()["error"]["code"] == "id_taken"
    assert (await new_course(client, teacher, "Bad_Id")).status_code == 422

    # A lesson of the official course cannot be claimed by naming a new one after it.
    starts = await templates(client, teacher, "en", "ru")
    await client.put(
        f"{STUDIO}/courses/my-course/topics/my-topic",
        headers=teacher,
        json={"topic": write({**starts["topic"], "id": "my-topic"})},
    )
    stolen = await client.put(
        f"{STUDIO}/courses/my-course/lessons/notes-on-the-staff",
        headers=teacher,
        json={
            "topicId": "my-topic",
            "lesson": write({**starts["lesson"], "id": "notes-on-the-staff"}),
        },
    )
    assert stolen.status_code == 422
    assert "this id is already in use" in str(stolen.json()["error"]["details"])
    # The same for a topic.
    stolen = await client.put(
        f"{STUDIO}/courses/my-course/topics/notation-basics",
        headers=teacher,
        json={"topic": write({**starts["topic"], "id": "notation-basics"})},
    )
    assert stolen.status_code == 422
    official = await client.get(f"{API}/content/lessons/notes-on-the-staff", headers=teacher)
    assert official.json()["title"] == "Notes on the staff"


async def test_nobody_but_the_author_edits_a_course(
    client: httpx.AsyncClient,
    teacher: Headers,
    colleague: Headers,
    root: Headers,
    settings: Settings,
) -> None:
    await new_course(client, teacher)
    course = f"{STUDIO}/courses/my-course"
    publication = {"visibility": "public"}

    # Private: for another teacher it does not exist.
    for method, url, body in [
        ("GET", course, None),
        ("GET", f"{course}/course", None),
        ("PUT", f"{course}/course", {}),
        ("PUT", f"{course}/publication", publication),
    ]:
        refused = await client.request(method, url, headers=colleague, json=body)
        assert refused.status_code == 404, (method, url)
        assert refused.json()["error"]["code"] == "course_not_found"

    # Public: they can read it as a learner would, and still not touch it.
    await client.put(f"{course}/publication", headers=teacher, json=publication)
    assert (
        await client.get(f"{API}/content/courses/my-course", headers=colleague)
    ).status_code == 200
    for method, url, body in [
        ("GET", course, None),
        ("PUT", f"{course}/publication", {"archived": True}),
    ]:
        refused = await client.request(method, url, headers=colleague, json=body)
        assert refused.status_code == 403, (method, url)
        assert refused.json()["error"]["code"] == "author_required"

    # Root holds every permission there is, and editing the work of others is not one.
    await client.post(f"{API}/users/me/teacher", headers=root)
    assert (await client.get(course, headers=root)).status_code == 403
    hide = await client.put(f"{course}/publication", headers=root, json={"archived": True})
    assert hide.status_code == 403
    assert (await studio(client, teacher))["courses"][0]["publication"]["archived"] is False


async def test_an_author_owns_a_limited_number_of_courses(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, settings: Settings
) -> None:
    app.state.settings = settings.model_copy(update={"authoring_max_courses": 2})
    try:
        assert (await new_course(client, teacher, "one")).status_code == 201
        assert (await new_course(client, teacher, "two")).status_code == 201
        refused = await new_course(client, teacher, "three")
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
    url = f"{STUDIO}/lessons/my-lesson"

    opened = (await client.get(url, headers=teacher)).json()
    assert (opened["locales"], opened["defaultLocale"]) == (["en", "ru"], "en")
    assert opened["publication"]["visibility"] == "private"
    assert opened["lesson"]["title"]["$t"] == {"en": "Text (en)", "ru": "Text (ru)"}
    assert opened["revision"] == created.json()["revision"]
    [mine] = (await studio(client, teacher))["lessons"]
    assert (mine["id"], mine["kind"], mine["title"]["ru"]) == ("my-lesson", "lesson", "Text (ru)")

    # Private: a learner neither finds nor opens it.
    assert "my-lesson" not in await hub(client, auth)
    assert (await client.get(f"{API}/content/lessons/my-lesson", headers=auth)).status_code == 404

    opened["lesson"]["title"]["$t"]["en"] = "Triads"
    saved = await client.put(
        url, headers=teacher, json={"baseRevision": opened["revision"], "lesson": opened["lesson"]}
    )
    assert saved.status_code == 200, saved.text
    published = await client.put(
        f"{url}/publication", headers=teacher, json={"visibility": "public"}
    )
    assert published.json()["visibility"] == "public"

    assert "my-lesson" in await hub(client, auth)
    served = (await client.get(f"{API}/content/lessons/my-lesson", headers=auth)).json()
    assert (served["title"], served["courseId"], served["canEdit"]) == ("Triads", None, False)
    assert (await client.get(f"{API}/content/lessons/my-lesson", headers=teacher)).json()["canEdit"]
    started = await client.post(
        f"{API}/attempts", headers=auth, json={"kind": "lesson_test", "targetId": "my-lesson"}
    )
    assert started.status_code == 200, started.text


async def test_a_dry_run_checks_a_standalone_lesson_without_saving(
    client: httpx.AsyncClient, teacher: Headers
) -> None:
    checked = await new_lesson(client, teacher, dryRun="true")
    assert checked.status_code == 200 and checked.json()["saved"] is False
    assert (await client.get(f"{STUDIO}/lessons/my-lesson", headers=teacher)).status_code == 404
    assert (await studio(client, teacher))["lessons"] == []


async def test_a_standalone_lesson_is_checked_like_any_lesson(
    client: httpx.AsyncClient, teacher: Headers
) -> None:
    starts = await templates(client, teacher, "en", "ru")

    async def save(lesson: dict[str, Any], **extra: Any) -> httpx.Response:
        body = {"locales": ["en", "ru"], "defaultLocale": "en", "lesson": lesson, **extra}
        # Checked only: nothing here is meant to be stored.
        return await client.put(
            f"{STUDIO}/lessons/my-lesson", headers=teacher, json=body, params={"dryRun": "true"}
        )

    def problems(response: httpx.Response) -> str:
        assert response.status_code == 422, response.text
        assert response.json()["error"]["code"] == "content_invalid"
        return str(response.json()["error"]["details"]["problems"])

    # The main language is required; a translation may wait, with a warning.
    only_russian = write({**starts["lesson"], "id": "my-lesson"}, languages=("ru",))
    assert "missing translation for" in problems(await save(only_russian))
    only_english = write({**starts["lesson"], "id": "my-lesson"}, languages=("en",))
    waiting = await save(only_english)
    assert waiting.status_code == 200
    assert {problem["severity"] for problem in waiting.json()["problems"]} == {"warning"}

    lesson = write({**starts["lesson"], "id": "my-lesson"})
    assert "`id` must be 'my-lesson'" in problems(await save({**lesson, "id": "other"}))
    assert "no glossary for xx" in problems(await save(lesson, locales=["en", "xx"]))
    assert "default language" in problems(await save(lesson, defaultLocale="zh"))
    assert "at least one language" in problems(await save(lesson, locales=[], defaultLocale=""))

    broken = write({**starts["lesson"], "id": "my-lesson"})
    broken["steps"][0]["blocks"][0]["text"]["$t"]["en"] = "An interval {{interval:zz}}"
    assert "interval" in problems(await save(broken))
    unanswerable = write({**starts["lesson"], "id": "my-lesson"})
    unanswerable["test"]["items"] = [{"exercise": {**starts["exercises"]["theory-choice"]}}]
    unanswerable = write(unanswerable)
    unanswerable["test"]["items"][0]["exercise"]["solution"] = {"correct": ["nope"]}
    assert problems(await save(unanswerable))


async def test_the_languages_of_a_lesson_are_fixed_once_it_exists(
    client: httpx.AsyncClient, teacher: Headers
) -> None:
    await new_lesson(client, teacher, locales=("ru",))
    opened = (await client.get(f"{STUDIO}/lessons/my-lesson", headers=teacher)).json()
    assert (opened["locales"], opened["defaultLocale"]) == (["ru"], "ru")
    saved = await client.put(
        f"{STUDIO}/lessons/my-lesson",
        headers=teacher,
        json={
            "baseRevision": opened["revision"],
            "locales": ["en", "ru", "zh"],
            "defaultLocale": "zh",
            "lesson": opened["lesson"],
        },
    )
    assert saved.status_code == 200
    again = (await client.get(f"{STUDIO}/lessons/my-lesson", headers=teacher)).json()
    assert (again["locales"], again["defaultLocale"]) == (["ru"], "ru")
    # It is served in its own language whatever is asked for.
    served = await client.get(
        f"{API}/content/lessons/my-lesson", headers=teacher, params={"lang": "en"}
    )
    assert served.json()["title"] == "Text (ru)"


async def test_two_edits_of_one_lesson_do_not_overwrite_each_other(
    client: httpx.AsyncClient, teacher: Headers
) -> None:
    await new_lesson(client, teacher)
    url = f"{STUDIO}/lessons/my-lesson"
    mine = (await client.get(url, headers=teacher)).json()
    theirs = (await client.get(url, headers=teacher)).json()
    theirs["lesson"]["title"]["$t"]["en"] = "Theirs"
    first = await client.put(
        url, headers=teacher, json={"baseRevision": theirs["revision"], "lesson": theirs["lesson"]}
    )
    assert first.status_code == 200
    mine["lesson"]["title"]["$t"]["en"] = "Mine"
    second = await client.put(
        url, headers=teacher, json={"baseRevision": mine["revision"], "lesson": mine["lesson"]}
    )
    assert second.status_code == 409 and second.json()["error"]["code"] == "content_changed"
    assert (await client.get(url, headers=teacher)).json()["lesson"]["title"]["$t"][
        "en"
    ] == "Theirs"


async def test_nobody_but_the_author_edits_a_standalone_lesson(
    client: httpx.AsyncClient, teacher: Headers, colleague: Headers
) -> None:
    await new_lesson(client, teacher)
    url = f"{STUDIO}/lessons/my-lesson"
    mine = (await client.get(url, headers=teacher)).json()
    edit = {"baseRevision": mine["revision"], "lesson": mine["lesson"]}

    assert (await client.get(url, headers=colleague)).status_code == 404
    assert (await client.put(url, headers=colleague, json=edit)).status_code == 404
    hide = await client.put(f"{url}/publication", headers=colleague, json={"archived": True})
    assert hide.status_code == 404
    # Creating a lesson under an id that is taken is refused, whoever owns it.
    assert (await new_lesson(client, colleague)).status_code == 422

    await client.put(f"{url}/publication", headers=teacher, json={"visibility": "public"})
    assert (await client.get(url, headers=colleague)).status_code == 403
    assert (await client.put(url, headers=colleague, json=edit)).status_code == 403
    assert (await client.get(url, headers=teacher)).json()["lesson"] == mine["lesson"]


async def test_a_lesson_of_a_course_is_edited_through_its_course(
    client: httpx.AsyncClient, author: Headers
) -> None:
    url = f"{STUDIO}/lessons/notes-on-the-staff"
    assert (await client.get(url, headers=author)).status_code == 404
    hide = await client.put(f"{url}/publication", headers=author, json={"archived": True})
    assert hide.status_code == 404
    through_course = await client.get(
        f"{STUDIO}/courses/{OFFICIAL_COURSE}/lessons/notes-on-the-staff", headers=author
    )
    assert through_course.status_code == 200
    # Its id cannot be reused for a standalone lesson either.
    assert (await new_lesson(client, author, "notes-on-the-staff")).status_code == 422


async def test_an_author_owns_a_limited_number_of_lessons(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, settings: Settings
) -> None:
    app.state.settings = settings.model_copy(update={"authoring_max_lessons": 2})
    try:
        await new_course(client, teacher)
        starts = await templates(client, teacher, "en", "ru")
        await client.put(
            f"{STUDIO}/courses/my-course/topics/my-topic",
            headers=teacher,
            json={"topic": write({**starts["topic"], "id": "my-topic"})},
        )
        # Lessons count wherever they live: one alone, one in a course.
        assert (await new_lesson(client, teacher, "alone")).status_code == 200
        in_course = await client.put(
            f"{STUDIO}/courses/my-course/lessons/in-course",
            headers=teacher,
            json={"topicId": "my-topic", "lesson": write({**starts["lesson"], "id": "in-course"})},
        )
        assert in_course.status_code == 200, in_course.text
        for refused in (
            await new_lesson(client, teacher, "third"),
            await client.put(
                f"{STUDIO}/courses/my-course/lessons/fourth",
                headers=teacher,
                json={"topicId": "my-topic", "lesson": write({**starts["lesson"], "id": "fourth"})},
            ),
        ):
            assert refused.status_code == 409
            assert refused.json()["error"]["code"] == "limit_reached"
        # Editing what exists is not creating.
        opened = (await client.get(f"{STUDIO}/lessons/alone", headers=teacher)).json()
        edited = await client.put(
            f"{STUDIO}/lessons/alone",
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
