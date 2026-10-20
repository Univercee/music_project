"""What the author of the course may do, and the content editor API."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.content.provider import ContentCache
from app.content.reader import ContentReader
from tests.conftest import COURSE, new_client, register

pytestmark = pytest.mark.db

API = "/api/v1"
STUDIO = f"{API}/authoring"
EDITOR = f"{STUDIO}/{COURSE}"
# The editor works on the documents of the course, which name its topics and lessons
# by the last part of their address...
LESSON_1 = "notes-on-the-staff"
LESSON_2 = "rhythm-and-intervals"
TOPIC = "notation-basics"
Headers = dict[str, str]


def at(name: str) -> str:
    """...and everything else names them by the whole of it."""
    return f"{COURSE}/{name}"


def _url(kind: str, key: str) -> str:
    return f"{EDITOR}/{kind}/{key}" if key else f"{EDITOR}/{kind}"  # the course has no id


async def opened(client: httpx.AsyncClient, author: Headers, kind: str, key: str) -> dict[str, Any]:
    """Open a document in the editor: its draft and the revision the edit starts from."""
    response = await client.get(_url(kind, key), headers=author)
    assert response.status_code == 200, response.text
    document: dict[str, Any] = response.json()
    return document


async def save(
    client: httpx.AsyncClient,
    author: Headers,
    kind: str,
    key: str,
    document: dict[str, Any],
    **params: str,
) -> httpx.Response:
    """Save a document opened in the editor. One that was not opened (it has no
    revision) is new: it is posted, and named by the server after its title."""
    name = kind.rstrip("s")
    if "revision" not in document:
        body = {key: document[key] for key in (name, "topicId") if key in document}
        return await client.post(f"{EDITOR}/{kind}", headers=author, json=body, params=params)
    body = {"baseRevision": document["revision"], name: document[name]}
    return await client.put(_url(kind, key), headers=author, json=body, params=params)


def problems(response: httpx.Response) -> list[dict[str, str]]:
    assert response.status_code == 422, response.text
    body = response.json()["error"]
    assert body["code"] == "content_invalid"
    found: list[dict[str, str]] = body["details"]["problems"]
    return found


def write(node: Any) -> Any:
    """Fill every empty text of a template, as an author would."""
    if isinstance(node, dict):
        if "$t" in node:
            return {"$t": {locale: f"Text ({locale})" for locale in node["$t"]}}
        return {key: write(value) for key, value in node.items()}
    return [write(item) for item in node] if isinstance(node, list) else node


async def new_document(
    client: httpx.AsyncClient, author: Headers, kind: str, key: str
) -> dict[str, Any]:
    """A filled-in template, titled so that the name it is given is `key`."""
    templates = (await client.get(f"{STUDIO}/templates", headers=author)).json()
    draft: dict[str, Any] = write(templates[kind])
    draft["title"]["$t"]["en"] = key.replace("-", " ").capitalize()
    return draft


# A signed-in learner: content is served to accounts, not to the world.
READER: Headers = {}


@pytest.fixture(autouse=True)
async def reader(app: FastAPI, client: httpx.AsyncClient) -> None:
    async with new_client(app) as browser:
        READER.clear()
        READER.update(await register(browser, "reader@example.com"))


async def course(client: httpx.AsyncClient, lang: str = "en") -> dict[str, Any]:
    response = await client.get(f"{API}/content/{COURSE}", params={"lang": lang}, headers=READER)
    tree: dict[str, Any] = response.json()
    return tree


async def lesson(client: httpx.AsyncClient, key: str, lang: str = "en") -> dict[str, Any]:
    response = await client.get(f"{API}/content/{at(key)}", params={"lang": lang}, headers=READER)
    body: dict[str, Any] = response.json()
    return body


# -------------------------------------------------------------- nothing is locked


async def test_the_author_can_open_everything(client: httpx.AsyncClient, author: Headers) -> None:
    progress = (await client.get(f"{API}/progress/{COURSE}", headers=author)).json()
    assert all(entry["unlocked"] for entry in progress["lessons"].values())
    topic = progress["topics"][at(TOPIC)]
    assert topic["unlocked"] and topic["checkUnlocked"]
    # Nothing was completed: the lessons are open, not done.
    assert progress["lessons"][at(LESSON_2)]["status"] == "not_started"

    for kind, target in [
        ("lesson_test", at(LESSON_2)),
        ("practice", f"{at(LESSON_2)}/tap-the-rhythm"),
        ("topic_check", at(TOPIC)),
    ]:
        started = await client.post(
            f"{API}/attempts", headers=author, json={"kind": kind, "targetId": target}
        )
        assert started.status_code == 200, (kind, started.text)
    position = await client.put(
        f"{API}/progress/{at(LESSON_2)}/position", headers=author, json={"stepIndex": 5}
    )
    assert position.status_code == 204


async def test_learners_stay_restricted(client: httpx.AsyncClient, auth: Headers) -> None:
    progress = (await client.get(f"{API}/progress/{COURSE}", headers=auth)).json()
    assert not progress["lessons"][at(LESSON_2)]["unlocked"]
    started = await client.post(
        f"{API}/attempts", headers=auth, json={"kind": "lesson_test", "targetId": at(LESSON_2)}
    )
    assert started.status_code == 403


async def test_hidden_lessons_are_visible_to_the_author_only(
    client: httpx.AsyncClient, author: Headers, auth: Headers
) -> None:
    document = await opened(client, author, "lessons", LESSON_2)
    document["lesson"]["retired"] = True
    assert (await save(client, author, "lessons", LESSON_2, document)).status_code == 200

    listed = [entry["id"] for entry in (await course(client))["topics"][0]["lessons"]]
    assert listed == [at(LESSON_1)]
    learner = (await client.get(f"{API}/progress/{COURSE}", headers=auth)).json()
    assert at(LESSON_2) not in learner["lessons"]

    for_author = (await client.get(f"{API}/progress/{COURSE}", headers=author)).json()
    assert for_author["lessons"][at(LESSON_2)]["unlocked"]
    started = await client.post(
        f"{API}/attempts", headers=author, json={"kind": "lesson_test", "targetId": at(LESSON_2)}
    )
    assert started.status_code == 200


# ------------------------------------------------------------------ who may edit


async def test_the_editor_is_for_the_author_alone(
    app: FastAPI, client: httpx.AsyncClient, auth: Headers, root: Headers
) -> None:
    requests = [
        ("GET", EDITOR),
        ("GET", f"{STUDIO}/templates"),
        ("GET", STUDIO),
        ("GET", f"{EDITOR}/course"),
        ("GET", f"{EDITOR}/topics/{TOPIC}"),
        ("GET", f"{EDITOR}/lessons/{LESSON_1}"),
        ("PUT", f"{EDITOR}/course"),
        ("PUT", f"{EDITOR}/topics/{TOPIC}"),
        ("PUT", f"{EDITOR}/lessons/{LESSON_1}"),
    ]
    async with new_client(app) as browser:
        teacher = await register(browser, "teacher@example.com", role="teacher")
    for method, url in requests:
        # Without the teacher role there is no studio at all, whoever asks: a
        # learner, or root, who runs the installation but does not author.
        for other in (auth, root):
            refused = await client.request(method, url, headers=other, json={})
            assert refused.status_code == 403, (method, url)
            assert refused.json()["error"]["code"] == "teacher_required"
        assert (await client.request(method, url, json={})).status_code == 401, (method, url)
        if COURSE not in url:
            continue
        # Another teacher has a studio of their own, and this course is not in it.
        foreign = await client.request(method, url, headers=teacher, json={})
        assert foreign.status_code == 403, (method, url)
        assert foreign.json()["error"]["code"] == "author_required"


# ---------------------------------------------------------------------- reading


async def test_the_tree_lists_the_whole_course(client: httpx.AsyncClient, author: Headers) -> None:
    tree = (await client.get(EDITOR, headers=author)).json()
    assert tree["locales"] == ["en", "ru", "zh"] and tree["defaultLocale"] == "en"
    topic = tree["topics"][0]
    assert topic["id"] == TOPIC and topic["title"]["ru"] == "Основы нотной записи"
    assert [(entry["id"], entry["retired"]) for entry in topic["lessons"]] == [
        (LESSON_1, False),
        (LESSON_2, False),
    ]
    assert topic["lessons"][0]["title"]["zh"] == "五线谱上的音符"


async def test_a_draft_carries_every_language(client: httpx.AsyncClient, author: Headers) -> None:
    document = await opened(client, author, "lessons", LESSON_1)
    assert document["topicId"] == TOPIC and document["revision"]
    assert document["lesson"]["title"] == {
        "$key": "title",
        "$t": {"en": "Notes on the staff", "ru": "Ноты на нотном стане", "zh": "五线谱上的音符"},
    }
    missing = await client.get(f"{EDITOR}/lessons/no-such-lesson", headers=author)
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "lesson_not_found"
    assert (await client.get(f"{EDITOR}/lessons/Not_A_Slug", headers=author)).status_code == 422


# ----------------------------------------------------------------------- editing


async def test_an_edit_is_live_at_once_in_the_language_it_was_made(
    client: httpx.AsyncClient, author: Headers
) -> None:
    before = await client.get(
        f"{API}/content/{at(LESSON_1)}", params={"lang": "ru"}, headers=READER
    )
    document = await opened(client, author, "lessons", LESSON_1)
    document["lesson"]["title"]["$t"]["ru"] = "Ноты и нотный стан"

    saved = await save(client, author, "lessons", LESSON_1, document)
    assert saved.status_code == 200, saved.text
    assert saved.json()["saved"] is True and saved.json()["problems"] == []

    after = await client.get(f"{API}/content/{at(LESSON_1)}", params={"lang": "ru"}, headers=READER)
    assert after.json()["title"] == "Ноты и нотный стан"
    assert (await lesson(client, LESSON_1, "en"))["title"] == "Notes on the staff"
    assert (await course(client, "ru"))["topics"][0]["lessons"][0]["title"] == "Ноты и нотный стан"
    # Caches are told: the version, and with it the ETag, has changed.
    assert after.headers["etag"] != before.headers["etag"]
    assert "no-cache" in after.headers["cache-control"]

    reopened = await opened(client, author, "lessons", LESSON_1)
    assert reopened["lesson"]["title"]["$key"] == "title"  # the same text keeps its key
    assert reopened["revision"] == saved.json()["revision"]


async def test_blocks_can_be_added_and_optional_texts_cleared(
    client: httpx.AsyncClient, author: Headers
) -> None:
    document = await opened(client, author, "lessons", LESSON_1)
    blocks = document["lesson"]["steps"][0]["blocks"]
    note = {"en": "Read slowly.", "ru": "Читайте не спеша.", "zh": "慢慢读。"}
    blocks.append({"type": "callout", "variant": "warning", "text": {"$t": note}})
    assert blocks[1]["caption"]["$t"]["en"]  # the first notation example has a caption
    blocks[1]["caption"]["$t"] = {"en": "", "ru": "", "zh": ""}
    assert (await save(client, author, "lessons", LESSON_1, document)).status_code == 200

    step = (await lesson(client, LESSON_1, "ru"))["steps"][0]
    assert step["blocks"][-1] == {
        "type": "callout",
        "variant": "warning",
        "text": "Читайте не спеша.",
    }
    assert step["blocks"][1]["caption"] is None


async def test_a_missing_translation_warns_but_a_missing_default_blocks(
    client: httpx.AsyncClient, author: Headers
) -> None:
    document = await opened(client, author, "lessons", LESSON_1)
    document["lesson"]["title"]["$t"]["zh"] = ""
    saved = await save(client, author, "lessons", LESSON_1, document)
    assert saved.status_code == 200
    assert saved.json()["problems"] == [
        {
            "severity": "warning",
            "where": f"lesson:{LESSON_1} [zh]",
            "message": "missing translation for 'title'",
        }
    ]
    # Learners reading in that language get the default one.
    assert (await lesson(client, LESSON_1, "zh"))["title"] == "Notes on the staff"

    document = await opened(client, author, "lessons", LESSON_1)
    document["lesson"]["title"]["$t"]["en"] = "  "
    found = problems(await save(client, author, "lessons", LESSON_1, document))
    assert {"severity": "error", "where": f"lesson:{LESSON_1} [en]"}.items() <= found[0].items()
    assert (await lesson(client, LESSON_1, "en"))["title"] == "Notes on the staff"


async def test_invalid_content_is_refused_with_the_place_of_each_fault(
    client: httpx.AsyncClient, author: Headers
) -> None:
    version = (await course(client))["contentVersion"]

    typo = await opened(client, author, "lessons", LESSON_1)
    typo["lesson"]["estimatedMinuts"] = 45
    found = problems(await save(client, author, "lessons", LESSON_1, typo))
    assert found[0]["where"].endswith(f"{LESSON_1}/lesson.json")
    assert "estimatedMinuts" in found[0]["message"]

    unanswerable = await opened(client, author, "lessons", LESSON_1)
    quiz = next(s for s in unanswerable["lesson"]["steps"] if s["id"] == "g-line-question")
    quiz["exercise"]["solution"]["correct"] = ["fifth"]
    found = problems(await save(client, author, "lessons", LESSON_1, unanswerable))
    assert "unknown option" in found[0]["message"]

    bad_music = await opened(client, author, "lessons", LESSON_1)
    bad_music["lesson"]["steps"][0]["blocks"][1]["score"]["measures"][0][0]["keys"] = ["H4"]
    assert problems(await save(client, author, "lessons", LESSON_1, bad_music))

    bad_term = await opened(client, author, "lessons", LESSON_1)
    bad_term["lesson"]["title"]["$t"]["en"] = "The {{interval:M5}}"
    found = problems(await save(client, author, "lessons", LESSON_1, bad_term))
    assert "invalid interval" in found[0]["message"]

    renamed = await opened(client, author, "lessons", LESSON_1)
    renamed["lesson"]["id"] = "another-id"
    assert (
        "`id` cannot be changed"
        in problems(await save(client, author, "lessons", LESSON_1, renamed))[0]["message"]
    )

    assert (await course(client))["contentVersion"] == version  # nothing was saved


async def test_a_dry_run_checks_without_saving(client: httpx.AsyncClient, author: Headers) -> None:
    document = await opened(client, author, "lessons", LESSON_1)
    document["lesson"]["title"]["$t"]["en"] = "Changed"
    checked = await save(client, author, "lessons", LESSON_1, document, dryRun="true")
    assert checked.status_code == 200 and checked.json()["saved"] is False
    assert (await lesson(client, LESSON_1))["title"] == "Notes on the staff"
    # The edit can still be saved from the same starting point.
    assert (await save(client, author, "lessons", LESSON_1, document)).json()["saved"] is True


async def test_two_editors_cannot_overwrite_each_other(
    client: httpx.AsyncClient, author: Headers
) -> None:
    mine = await opened(client, author, "lessons", LESSON_1)
    theirs = await opened(client, author, "lessons", LESSON_1)
    theirs["lesson"]["title"]["$t"]["en"] = "Their title"
    assert (await save(client, author, "lessons", LESSON_1, theirs)).status_code == 200

    mine["lesson"]["description"]["$t"]["en"] = "My description"
    late = await save(client, author, "lessons", LESSON_1, mine)
    assert late.status_code == 409 and late.json()["error"]["code"] == "content_changed"
    assert (await lesson(client, LESSON_1))["title"] == "Their title"

    # A different document is unaffected by that save.
    other = await opened(client, author, "lessons", LESSON_2)
    assert (await save(client, author, "lessons", LESSON_2, other)).status_code == 200


# ---------------------------------------------------------------------- creating


async def test_a_new_lesson_starts_hidden_at_the_end_of_its_topic(
    client: httpx.AsyncClient, author: Headers, auth: Headers
) -> None:
    draft = await new_document(client, author, "lesson", "chords")
    # No identifier is asked for: whatever the draft holds in its place is not used,
    # and the lesson is named after its title.
    draft["id"] = "typed-by-hand"
    created = await save(client, author, "lessons", "", {"lesson": draft, "topicId": TOPIC})
    assert created.status_code == 200, created.text
    assert created.json()["id"] == at("chords") and created.json()["saved"] is True

    tree = (await client.get(EDITOR, headers=author)).json()["topics"][0]["lessons"]
    assert [(entry["id"], entry["retired"]) for entry in tree][-1] == ("chords", True)
    listed = [entry["id"] for entry in (await course(client))["topics"][0]["lessons"]]
    assert at("chords") not in listed

    # Showing it puts it in the course, locked behind the lessons before it.
    document = await opened(client, author, "lessons", "chords")
    assert document["topicId"] == TOPIC
    document["lesson"]["retired"] = False
    assert (await save(client, author, "lessons", "chords", document)).status_code == 200
    listed = [entry["id"] for entry in (await course(client))["topics"][0]["lessons"]]
    assert listed == [at(LESSON_1), at(LESSON_2), at("chords")]
    progress = (await client.get(f"{API}/progress/{COURSE}", headers=auth)).json()
    assert progress["lessons"][at("chords")] == {
        "status": "not_started",
        "unlocked": False,
        "lastStep": 0,
        "bestScore": None,
    }


async def test_a_new_lesson_needs_an_existing_topic_and_gets_a_name_of_its_own(
    client: httpx.AsyncClient, author: Headers
) -> None:
    draft = await new_document(client, author, "lesson", "chords")
    homeless = await save(client, author, "lessons", "", {"lesson": draft, "topicId": "nope"})
    assert homeless.status_code == 404 and homeless.json()["error"]["code"] == "topic_not_found"

    # A title another lesson of the course has does not overwrite that lesson: the
    # new one is numbered.
    same = await new_document(client, author, "lesson", LESSON_1)
    for expected in (f"{LESSON_1}-2", f"{LESSON_1}-3"):
        created = await save(client, author, "lessons", "", {"lesson": same, "topicId": TOPIC})
        assert created.status_code == 200 and created.json()["id"] == at(expected)
    assert (await lesson(client, LESSON_1))["title"] == "Notes on the staff"

    # A dry run says what the name would be, and takes nothing.
    tried = await save(
        client, author, "lessons", "", {"lesson": draft, "topicId": TOPIC}, dryRun="true"
    )
    assert tried.json() == {**tried.json(), "id": at("chords"), "saved": False}
    assert (await client.get(f"{EDITOR}/lessons/chords", headers=author)).status_code == 404

    # A lesson is changed with what it was opened with; there is no saving onto a name.
    unopened = await client.put(
        f"{EDITOR}/lessons/{LESSON_1}", headers=author, json={"lesson": same}
    )
    assert unopened.status_code == 422
    nowhere = await client.put(
        f"{EDITOR}/lessons/chords", headers=author, json={"baseRevision": "0" * 16, "lesson": draft}
    )
    assert nowhere.status_code == 404
    bad = await client.get(f"{EDITOR}/lessons/Bad_Id", headers=author)
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "validation_error"


async def test_a_name_is_made_from_the_title_in_the_main_language(
    client: httpx.AsyncClient, author: Headers
) -> None:
    async def named(titles: dict[str, str]) -> str:
        draft = await new_document(client, author, "topic", "x")
        draft["title"]["$t"] = titles
        created = await save(client, author, "topics", "", {"topic": draft})
        assert created.status_code == 200, created.text
        name: str = created.json()["id"]
        return name

    # English is the main language of this course: its title is what counts.
    first = await named({"en": "Major & minor: triads!", "ru": "Трезвучия", "zh": "三和弦"})
    assert first == at("major-minor-triads")
    # Cyrillic is transliterated, whichever language the text is filed under.
    cyrillic = await named({"en": "Основы сольфеджио", "ru": "Основы", "zh": "基础"})
    assert cyrillic == at("osnovy-solfedzhio")
    # A title with no letters that can be, falls back on what the thing is.
    assert await named({"en": "三和弦", "ru": "Трезвучия", "zh": "三和弦"}) == at("topic")
    assert await named({"en": "音程", "ru": "Интервалы", "zh": "音程"}) == at("topic-2")


async def test_a_new_topic_is_empty_and_cannot_be_shown_until_it_has_a_lesson(
    client: httpx.AsyncClient, author: Headers
) -> None:
    draft = await new_document(client, author, "topic", "harmony")
    created = await save(client, author, "topics", "", {"topic": draft})
    assert created.status_code == 200 and created.json()["id"] == at("harmony")
    tree = (await client.get(EDITOR, headers=author)).json()["topics"]
    assert [(topic["id"], topic["retired"], topic["lessons"]) for topic in tree][-1] == (
        "harmony",
        True,
        [],
    )
    assert [topic["id"] for topic in (await course(client))["topics"]] == [at(TOPIC)]

    document = await opened(client, author, "topics", "harmony")
    document["topic"]["retired"] = False
    found = problems(await save(client, author, "topics", "harmony", document))
    assert found[0] == {
        "severity": "error",
        "where": "topic:harmony",
        "message": "a topic shown to learners needs at least one lesson",
    }

    lesson_draft = await new_document(client, author, "lesson", "triads")
    lesson_draft["retired"] = False
    added = await save(
        client, author, "lessons", "", {"lesson": lesson_draft, "topicId": "harmony"}
    )
    assert added.status_code == 200
    document = await opened(client, author, "topics", "harmony")
    document["topic"]["retired"] = False
    assert (await save(client, author, "topics", "harmony", document)).status_code == 200
    assert [topic["id"] for topic in (await course(client))["topics"]] == [
        at(TOPIC),
        at("harmony"),
    ]

    prefilled = await new_document(client, author, "topic", "rhythm")
    prefilled["lessons"] = [LESSON_1]
    assert (
        "starts without lessons"
        in problems(await save(client, author, "topics", "", {"topic": prefilled}))[0]["message"]
    )


# --------------------------------------------------------------------- ordering


async def test_lessons_and_topics_can_be_reordered_but_not_dropped(
    client: httpx.AsyncClient, author: Headers
) -> None:
    document = await opened(client, author, "topics", TOPIC)
    document["topic"]["lessons"] = [LESSON_2, LESSON_1]
    assert (await save(client, author, "topics", TOPIC, document)).status_code == 200
    listed = [entry["id"] for entry in (await course(client))["topics"][0]["lessons"]]
    assert listed == [at(LESSON_2), at(LESSON_1)]

    document = await opened(client, author, "topics", TOPIC)
    document["topic"]["lessons"] = [LESSON_1]
    assert (
        "not added or removed"
        in problems(await save(client, author, "topics", TOPIC, document))[0]["message"]
    )

    draft = await new_document(client, author, "topic", "harmony")
    await save(client, author, "topics", "", {"topic": draft})
    document = await opened(client, author, "course", "")
    topics = document["course"]["topics"]
    assert topics[0] == TOPIC and topics[-1] == "harmony"
    reordered = ["harmony", *topics[:-1]]
    document["course"]["topics"] = reordered
    document["course"]["title"]["$t"]["en"] = "Solfeggio from scratch"
    assert (await save(client, author, "course", "", document)).status_code == 200
    tree = (await client.get(EDITOR, headers=author)).json()
    assert [topic["id"] for topic in tree["topics"]] == reordered
    assert (await course(client))["title"] == "Solfeggio from scratch"

    for change in ({"topics": [TOPIC]}, {"locales": ["en"]}, {"defaultLocale": "ru"}, {"id": "x"}):
        document = await opened(client, author, "course", "")
        document["course"].update(change)
        assert problems(await save(client, author, "course", "", document)), change


async def test_steps_can_be_removed_and_renamed(
    client: httpx.AsyncClient, author: Headers, auth: Headers
) -> None:
    # A learner has read to the end of the lesson and started its last practice.
    last = len((await lesson(client, LESSON_1))["steps"]) - 1
    position = f"{API}/progress/{at(LESSON_1)}/position"
    assert (await client.put(position, headers=auth, json={"stepIndex": last})).status_code == 204
    target = {"kind": "practice", "targetId": f"{at(LESSON_1)}/dictation"}
    attempt = (await client.post(f"{API}/attempts", headers=auth, json=target)).json()

    document = await opened(client, author, "lessons", LESSON_1)
    steps = document["lesson"]["steps"]
    assert steps[-1]["id"] == "dictation"
    document["lesson"]["steps"] = [{**steps[0], "id": "the-staff"}, *steps[1:-1]]
    assert (await save(client, author, "lessons", LESSON_1, document)).status_code == 200

    shown = [step["id"] for step in (await lesson(client, LESSON_1))["steps"]]
    assert shown[0] == "the-staff" and "dictation" not in shown
    # Nothing the learner has is broken: the position is kept, the attempt goes on,
    # and only starting that practice anew is no longer possible.
    progress = (await client.get(f"{API}/progress/{COURSE}", headers=auth)).json()
    assert progress["lessons"][at(LESSON_1)]["lastStep"] == last
    kept = await client.get(f"{API}/attempts/{attempt['id']}", headers=auth)
    assert kept.status_code == 200 and kept.json()["items"] == attempt["items"]
    again = await client.post(f"{API}/attempts", headers=auth, json={**target, "restart": True})
    assert again.status_code == 404


# ------------------------------------------------- replicas and running attempts


async def test_every_replica_serves_an_edit_at_once(
    app: FastAPI, client: httpx.AsyncClient, author: Headers
) -> None:
    # Another process sharing the database, with loaded copies of its own.
    elsewhere = ContentCache()

    async def served() -> tuple[str, str]:
        async with app.state.db.session_factory() as session:
            replica = ContentReader(session, elsewhere, app.state.glossaries)
            content = await replica.load(await replica.lesson_root(at(LESSON_1)))
            return content.version, content.lesson_out(at(LESSON_1), "en").title

    old, title = await served()
    assert title == "Notes on the staff"

    document = await opened(client, author, "lessons", LESSON_1)
    document["lesson"]["title"]["$t"]["en"] = "Edited elsewhere"
    new = (await save(client, author, "lessons", LESSON_1, document)).json()["contentVersion"]
    assert new != old

    # No waiting and no special request: the very next one gets the edit.
    assert await served() == (new, "Edited elsewhere")
    assert (await lesson(client, LESSON_1))["title"] == "Edited elsewhere"


async def test_an_attempt_in_progress_keeps_its_questions(
    client: httpx.AsyncClient, author: Headers, auth: Headers
) -> None:
    target = {"kind": "practice", "targetId": f"{at(LESSON_1)}/g-line-question"}
    attempt = (await client.post(f"{API}/attempts", headers=auth, json=target)).json()
    assert attempt["items"][0]["exercise"]["prompt"]["text"].startswith("In the treble clef")

    document = await opened(client, author, "lessons", LESSON_1)
    quiz = next(s for s in document["lesson"]["steps"] if s["id"] == "g-line-question")
    quiz["exercise"]["prompt"]["$t"]["en"] = "Where does G sit?"  # reworded: same key
    quiz["exercise"]["data"]["options"] = quiz["exercise"]["data"]["options"][:2]  # fewer options
    assert (await save(client, author, "lessons", LESSON_1, document)).status_code == 200

    # The attempt was dealt before the edit: it keeps its wording and all four options,
    # in every language, although two of those texts no longer exist in the lesson.
    resumed = (await client.get(f"{API}/attempts/{attempt['id']}", headers=auth)).json()
    assert resumed["items"][0]["exercise"] == attempt["items"][0]["exercise"]
    in_russian = await client.get(
        f"{API}/attempts/{attempt['id']}", headers=auth, params={"lang": "ru"}
    )
    options = in_russian.json()["items"][0]["exercise"]["response"]["options"]
    assert [option["text"] for option in options] == [
        "На первой линейке",
        "На второй линейке",
        "На третьей линейке",
        "На четвёртой линейке",
    ]
    graded = await client.post(
        f"{API}/attempts/{attempt['id']}/answers",
        headers=auth,
        json={"itemIndex": 0, "answer": {"kind": "choice", "selected": ["second"]}},
    )
    assert graded.json()["result"]["correct"] is True

    # Practising again deals the exercise as it is now.
    again = await client.post(f"{API}/attempts", headers=auth, json={**target, "restart": True})
    exercise = again.json()["items"][0]["exercise"]
    assert exercise["prompt"]["text"] == "Where does G sit?"
    assert len(exercise["response"]["options"]) == 2
