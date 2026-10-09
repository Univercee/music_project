"""The admin role, what it unlocks, and the content editor API."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.content.provider import ContentProvider
from app.core.config import Settings
from app.core.errors import NotFoundError
from scripts.set_role import set_role
from tests.conftest import ADMIN_EMAIL, LEARNER_EMAIL, PASSWORD, new_client, register

pytestmark = pytest.mark.db

API = "/api/v1"
EDITOR = f"{API}/admin/content"
LESSON_1 = "notes-on-the-staff"
LESSON_2 = "rhythm-and-intervals"
TOPIC = "notation-basics"
Headers = dict[str, str]


async def sign_up(client: httpx.AsyncClient, email: str) -> dict[str, Any]:
    response = await client.post(
        f"{API}/auth/register",
        json={"email": email, "password": PASSWORD, "displayName": "A", "locale": "en"},
    )
    assert response.status_code == 201, response.text
    user: dict[str, Any] = response.json()["user"]
    return user


def _url(kind: str, key: str) -> str:
    return f"{EDITOR}/{kind}/{key}" if key else f"{EDITOR}/{kind}"  # the course has no id


async def opened(client: httpx.AsyncClient, admin: Headers, kind: str, key: str) -> dict[str, Any]:
    """Open a document in the editor: its draft and the revision the edit starts from."""
    response = await client.get(_url(kind, key), headers=admin)
    assert response.status_code == 200, response.text
    document: dict[str, Any] = response.json()
    return document


async def save(
    client: httpx.AsyncClient,
    admin: Headers,
    kind: str,
    key: str,
    document: dict[str, Any],
    **params: str,
) -> httpx.Response:
    name = kind.rstrip("s")
    body = {"baseRevision": document.get("revision"), name: document[name]}
    if "topicId" in document:
        body["topicId"] = document["topicId"]
    return await client.put(_url(kind, key), headers=admin, json=body, params=params)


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
    client: httpx.AsyncClient, admin: Headers, kind: str, key: str
) -> dict[str, Any]:
    templates = (await client.get(f"{EDITOR}/templates", headers=admin)).json()
    return write({**templates[kind], "id": key})


async def course(client: httpx.AsyncClient, lang: str = "en") -> dict[str, Any]:
    tree: dict[str, Any] = (await client.get(f"{API}/content/course", params={"lang": lang})).json()
    return tree


async def lesson(client: httpx.AsyncClient, key: str, lang: str = "en") -> dict[str, Any]:
    response = await client.get(f"{API}/content/lessons/{key}", params={"lang": lang})
    body: dict[str, Any] = response.json()
    return body


# ------------------------------------------------------------------------- the role


async def test_the_first_account_becomes_admin(client: httpx.AsyncClient) -> None:
    assert (await sign_up(client, "first@example.com"))["role"] == "admin"
    assert (await sign_up(client, "second@example.com"))["role"] == "user"
    assert (await sign_up(client, "third@example.com"))["role"] == "user"


async def test_an_installation_says_whether_it_has_its_first_account(
    client: httpx.AsyncClient,
) -> None:
    assert (await client.get(f"{API}/auth/setup")).json() == {"hasAccounts": False}
    await sign_up(client, "first@example.com")
    assert (await client.get(f"{API}/auth/setup")).json() == {"hasAccounts": True}


async def test_simultaneous_first_registrations_make_one_admin(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    async def one(index: int) -> str:
        async with new_client(app) as browser:
            role: str = (await sign_up(browser, f"racer{index}@example.com"))["role"]
            return role

    roles = await asyncio.gather(*(one(index) for index in range(6)))
    assert sorted(roles) == ["admin", *["user"] * 5]


async def test_the_role_is_reported_and_can_be_changed_from_the_server(
    client: httpx.AsyncClient, admin: Headers, auth: Headers, settings: Settings
) -> None:
    assert (await client.get(f"{API}/users/me", headers=admin)).json()["role"] == "admin"
    assert (await client.get(f"{API}/users/me", headers=auth)).json()["role"] == "user"
    assert (await client.get(EDITOR, headers=auth)).status_code == 403

    assert (
        await set_role(settings, LEARNER_EMAIL.upper(), "admin") == f"{LEARNER_EMAIL} is now admin"
    )
    # No new sign-in is needed: the role is read on every request.
    assert (await client.get(EDITOR, headers=auth)).status_code == 200

    await set_role(settings, LEARNER_EMAIL, "user")
    assert (await client.get(EDITOR, headers=auth)).status_code == 403
    with pytest.raises(NotFoundError):
        await set_role(settings, "nobody@example.com", "admin")


async def test_a_role_cannot_be_claimed_through_the_api(
    client: httpx.AsyncClient, admin: Headers, auth: Headers
) -> None:
    patched = await client.patch(f"{API}/users/me", headers=auth, json={"role": "admin"})
    assert patched.status_code == 422
    assert (await client.get(f"{API}/users/me", headers=auth)).json()["role"] == "user"


# -------------------------------------------------------------- nothing is locked


async def test_an_admin_can_open_everything(client: httpx.AsyncClient, admin: Headers) -> None:
    progress = (await client.get(f"{API}/progress", headers=admin)).json()
    assert all(entry["unlocked"] for entry in progress["lessons"].values())
    assert progress["topics"][TOPIC]["unlocked"] and progress["topics"][TOPIC]["checkUnlocked"]
    # Nothing was completed: the lessons are open, not done.
    assert progress["lessons"][LESSON_2]["status"] == "not_started"

    for kind, target in [
        ("lesson_test", LESSON_2),
        ("practice", f"{LESSON_2}/tap-the-rhythm"),
        ("topic_check", TOPIC),
    ]:
        started = await client.post(
            f"{API}/attempts", headers=admin, json={"kind": kind, "targetId": target}
        )
        assert started.status_code == 200, (kind, started.text)
    position = await client.put(
        f"{API}/progress/lessons/{LESSON_2}/position", headers=admin, json={"stepIndex": 5}
    )
    assert position.status_code == 204


async def test_learners_stay_restricted(client: httpx.AsyncClient, auth: Headers) -> None:
    progress = (await client.get(f"{API}/progress", headers=auth)).json()
    assert not progress["lessons"][LESSON_2]["unlocked"]
    started = await client.post(
        f"{API}/attempts", headers=auth, json={"kind": "lesson_test", "targetId": LESSON_2}
    )
    assert started.status_code == 403


async def test_hidden_lessons_are_visible_to_admins_only(
    client: httpx.AsyncClient, admin: Headers, auth: Headers
) -> None:
    document = await opened(client, admin, "lessons", LESSON_2)
    document["lesson"]["retired"] = True
    assert (await save(client, admin, "lessons", LESSON_2, document)).status_code == 200

    listed = [entry["id"] for entry in (await course(client))["topics"][0]["lessons"]]
    assert listed == [LESSON_1]
    learner = (await client.get(f"{API}/progress", headers=auth)).json()
    assert LESSON_2 not in learner["lessons"]

    for_admin = (await client.get(f"{API}/progress", headers=admin)).json()
    assert for_admin["lessons"][LESSON_2]["unlocked"]
    started = await client.post(
        f"{API}/attempts", headers=admin, json={"kind": "lesson_test", "targetId": LESSON_2}
    )
    assert started.status_code == 200


# ------------------------------------------------------------------ who may edit


async def test_the_editor_is_for_admins(client: httpx.AsyncClient, auth: Headers) -> None:
    requests = [
        ("GET", EDITOR),
        ("GET", f"{EDITOR}/templates"),
        ("GET", f"{EDITOR}/course"),
        ("GET", f"{EDITOR}/topics/{TOPIC}"),
        ("GET", f"{EDITOR}/lessons/{LESSON_1}"),
        ("PUT", f"{EDITOR}/course"),
        ("PUT", f"{EDITOR}/topics/{TOPIC}"),
        ("PUT", f"{EDITOR}/lessons/{LESSON_1}"),
    ]
    for method, url in requests:
        as_learner = await client.request(method, url, headers=auth, json={})
        assert as_learner.status_code == 403, (method, url)
        assert as_learner.json()["error"]["code"] == "admin_required"
        assert (await client.request(method, url, json={})).status_code == 401, (method, url)


# ---------------------------------------------------------------------- reading


async def test_the_tree_lists_the_whole_course(client: httpx.AsyncClient, admin: Headers) -> None:
    tree = (await client.get(EDITOR, headers=admin)).json()
    assert tree["locales"] == ["en", "ru", "zh"] and tree["defaultLocale"] == "en"
    topic = tree["topics"][0]
    assert topic["id"] == TOPIC and topic["title"]["ru"] == "Основы нотной записи"
    assert [(entry["id"], entry["retired"]) for entry in topic["lessons"]] == [
        (LESSON_1, False),
        (LESSON_2, False),
    ]
    assert topic["lessons"][0]["title"]["zh"] == "五线谱上的音符"


async def test_a_draft_carries_every_language(client: httpx.AsyncClient, admin: Headers) -> None:
    document = await opened(client, admin, "lessons", LESSON_1)
    assert document["topicId"] == TOPIC and document["revision"]
    assert document["lesson"]["title"] == {
        "$key": "title",
        "$t": {"en": "Notes on the staff", "ru": "Ноты на нотном стане", "zh": "五线谱上的音符"},
    }
    missing = await client.get(f"{EDITOR}/lessons/no-such-lesson", headers=admin)
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "lesson_not_found"
    assert (await client.get(f"{EDITOR}/lessons/Not_A_Slug", headers=admin)).status_code == 422


# ----------------------------------------------------------------------- editing


async def test_an_edit_is_live_at_once_in_the_language_it_was_made(
    client: httpx.AsyncClient, admin: Headers
) -> None:
    before = await client.get(f"{API}/content/lessons/{LESSON_1}", params={"lang": "ru"})
    document = await opened(client, admin, "lessons", LESSON_1)
    document["lesson"]["title"]["$t"]["ru"] = "Ноты и нотный стан"

    saved = await save(client, admin, "lessons", LESSON_1, document)
    assert saved.status_code == 200, saved.text
    assert saved.json()["saved"] is True and saved.json()["problems"] == []

    after = await client.get(f"{API}/content/lessons/{LESSON_1}", params={"lang": "ru"})
    assert after.json()["title"] == "Ноты и нотный стан"
    assert (await lesson(client, LESSON_1, "en"))["title"] == "Notes on the staff"
    assert (await course(client, "ru"))["topics"][0]["lessons"][0]["title"] == "Ноты и нотный стан"
    # Caches are told: the version, and with it the ETag, has changed.
    assert after.headers["etag"] != before.headers["etag"]
    assert "no-cache" in after.headers["cache-control"]

    reopened = await opened(client, admin, "lessons", LESSON_1)
    assert reopened["lesson"]["title"]["$key"] == "title"  # the same text keeps its key
    assert reopened["revision"] == saved.json()["revision"]


async def test_blocks_can_be_added_and_optional_texts_cleared(
    client: httpx.AsyncClient, admin: Headers
) -> None:
    document = await opened(client, admin, "lessons", LESSON_1)
    blocks = document["lesson"]["steps"][0]["blocks"]
    note = {"en": "Read slowly.", "ru": "Читайте не спеша.", "zh": "慢慢读。"}
    blocks.append({"type": "callout", "variant": "warning", "text": {"$t": note}})
    assert blocks[1]["caption"]["$t"]["en"]  # the first notation example has a caption
    blocks[1]["caption"]["$t"] = {"en": "", "ru": "", "zh": ""}
    assert (await save(client, admin, "lessons", LESSON_1, document)).status_code == 200

    step = (await lesson(client, LESSON_1, "ru"))["steps"][0]
    assert step["blocks"][-1] == {
        "type": "callout",
        "variant": "warning",
        "text": "Читайте не спеша.",
    }
    assert step["blocks"][1]["caption"] is None


async def test_a_missing_translation_warns_but_a_missing_default_blocks(
    client: httpx.AsyncClient, admin: Headers
) -> None:
    document = await opened(client, admin, "lessons", LESSON_1)
    document["lesson"]["title"]["$t"]["zh"] = ""
    saved = await save(client, admin, "lessons", LESSON_1, document)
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

    document = await opened(client, admin, "lessons", LESSON_1)
    document["lesson"]["title"]["$t"]["en"] = "  "
    found = problems(await save(client, admin, "lessons", LESSON_1, document))
    assert {"severity": "error", "where": f"lesson:{LESSON_1} [en]"}.items() <= found[0].items()
    assert (await lesson(client, LESSON_1, "en"))["title"] == "Notes on the staff"


async def test_invalid_content_is_refused_with_the_place_of_each_fault(
    client: httpx.AsyncClient, admin: Headers
) -> None:
    version = (await course(client))["contentVersion"]

    typo = await opened(client, admin, "lessons", LESSON_1)
    typo["lesson"]["estimatedMinuts"] = 45
    found = problems(await save(client, admin, "lessons", LESSON_1, typo))
    assert found[0]["where"].endswith(f"{LESSON_1}/lesson.json")
    assert "estimatedMinuts" in found[0]["message"]

    unanswerable = await opened(client, admin, "lessons", LESSON_1)
    quiz = next(s for s in unanswerable["lesson"]["steps"] if s["id"] == "g-line-question")
    quiz["exercise"]["solution"]["correct"] = ["fifth"]
    found = problems(await save(client, admin, "lessons", LESSON_1, unanswerable))
    assert "unknown option" in found[0]["message"]

    bad_music = await opened(client, admin, "lessons", LESSON_1)
    bad_music["lesson"]["steps"][0]["blocks"][1]["score"]["measures"][0][0]["keys"] = ["H4"]
    assert problems(await save(client, admin, "lessons", LESSON_1, bad_music))

    bad_term = await opened(client, admin, "lessons", LESSON_1)
    bad_term["lesson"]["title"]["$t"]["en"] = "The {{interval:M5}}"
    found = problems(await save(client, admin, "lessons", LESSON_1, bad_term))
    assert "invalid interval" in found[0]["message"]

    renamed = await opened(client, admin, "lessons", LESSON_1)
    renamed["lesson"]["id"] = "another-id"
    assert (
        "`id` must be"
        in problems(await save(client, admin, "lessons", LESSON_1, renamed))[0]["message"]
    )

    assert (await course(client))["contentVersion"] == version  # nothing was saved


async def test_a_dry_run_checks_without_saving(client: httpx.AsyncClient, admin: Headers) -> None:
    document = await opened(client, admin, "lessons", LESSON_1)
    document["lesson"]["title"]["$t"]["en"] = "Changed"
    checked = await save(client, admin, "lessons", LESSON_1, document, dryRun="true")
    assert checked.status_code == 200 and checked.json()["saved"] is False
    assert (await lesson(client, LESSON_1))["title"] == "Notes on the staff"
    # The edit can still be saved from the same starting point.
    assert (await save(client, admin, "lessons", LESSON_1, document)).json()["saved"] is True


async def test_two_editors_cannot_overwrite_each_other(
    client: httpx.AsyncClient, admin: Headers
) -> None:
    mine = await opened(client, admin, "lessons", LESSON_1)
    theirs = await opened(client, admin, "lessons", LESSON_1)
    theirs["lesson"]["title"]["$t"]["en"] = "Their title"
    assert (await save(client, admin, "lessons", LESSON_1, theirs)).status_code == 200

    mine["lesson"]["description"]["$t"]["en"] = "My description"
    late = await save(client, admin, "lessons", LESSON_1, mine)
    assert late.status_code == 409 and late.json()["error"]["code"] == "content_changed"
    assert (await lesson(client, LESSON_1))["title"] == "Their title"

    # A different document is unaffected by that save.
    other = await opened(client, admin, "lessons", LESSON_2)
    assert (await save(client, admin, "lessons", LESSON_2, other)).status_code == 200


# ---------------------------------------------------------------------- creating


async def test_a_new_lesson_starts_hidden_at_the_end_of_its_topic(
    client: httpx.AsyncClient, admin: Headers, auth: Headers
) -> None:
    draft = await new_document(client, admin, "lesson", "chords")
    created = await save(client, admin, "lessons", "chords", {"lesson": draft, "topicId": TOPIC})
    assert created.status_code == 200, created.text

    tree = (await client.get(EDITOR, headers=admin)).json()["topics"][0]["lessons"]
    assert [(entry["id"], entry["retired"]) for entry in tree][-1] == ("chords", True)
    listed = [entry["id"] for entry in (await course(client))["topics"][0]["lessons"]]
    assert "chords" not in listed

    # Showing it puts it in the course, locked behind the lessons before it.
    document = await opened(client, admin, "lessons", "chords")
    assert document["topicId"] == TOPIC
    document["lesson"]["retired"] = False
    assert (await save(client, admin, "lessons", "chords", document)).status_code == 200
    listed = [entry["id"] for entry in (await course(client))["topics"][0]["lessons"]]
    assert listed == [LESSON_1, LESSON_2, "chords"]
    progress = (await client.get(f"{API}/progress", headers=auth)).json()
    assert progress["lessons"]["chords"] == {
        "status": "not_started",
        "unlocked": False,
        "lastStep": 0,
        "bestScore": None,
    }


async def test_creating_needs_a_free_id_and_an_existing_topic(
    client: httpx.AsyncClient, admin: Headers
) -> None:
    draft = await new_document(client, admin, "lesson", "chords")
    homeless = await save(client, admin, "lessons", "chords", {"lesson": draft, "topicId": "nope"})
    assert homeless.status_code == 404 and homeless.json()["error"]["code"] == "topic_not_found"

    # Saving without a base revision onto an existing lesson is not a way to overwrite it.
    taken = await new_document(client, admin, "lesson", LESSON_1)
    clash = await save(client, admin, "lessons", LESSON_1, {"lesson": taken, "topicId": TOPIC})
    assert clash.status_code == 409

    bad = await client.put(f"{EDITOR}/lessons/Bad_Id", headers=admin, json={"lesson": draft})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "validation_error"


async def test_a_new_topic_is_empty_and_cannot_be_shown_until_it_has_a_lesson(
    client: httpx.AsyncClient, admin: Headers
) -> None:
    draft = await new_document(client, admin, "topic", "harmony")
    assert (await save(client, admin, "topics", "harmony", {"topic": draft})).status_code == 200
    tree = (await client.get(EDITOR, headers=admin)).json()["topics"]
    assert [(topic["id"], topic["retired"], topic["lessons"]) for topic in tree][-1] == (
        "harmony",
        True,
        [],
    )
    assert [topic["id"] for topic in (await course(client))["topics"]] == [TOPIC]

    document = await opened(client, admin, "topics", "harmony")
    document["topic"]["retired"] = False
    found = problems(await save(client, admin, "topics", "harmony", document))
    assert found[0] == {
        "severity": "error",
        "where": "topic:harmony",
        "message": "a topic shown to learners needs at least one lesson",
    }

    lesson_draft = await new_document(client, admin, "lesson", "triads")
    lesson_draft["retired"] = False
    added = await save(
        client, admin, "lessons", "triads", {"lesson": lesson_draft, "topicId": "harmony"}
    )
    assert added.status_code == 200
    document = await opened(client, admin, "topics", "harmony")
    document["topic"]["retired"] = False
    assert (await save(client, admin, "topics", "harmony", document)).status_code == 200
    assert [topic["id"] for topic in (await course(client))["topics"]] == [TOPIC, "harmony"]

    prefilled = await new_document(client, admin, "topic", "rhythm")
    prefilled["lessons"] = [LESSON_1]
    assert (
        "starts without lessons"
        in problems(await save(client, admin, "topics", "rhythm", {"topic": prefilled}))[0][
            "message"
        ]
    )


# --------------------------------------------------------------------- ordering


async def test_lessons_and_topics_can_be_reordered_but_not_dropped(
    client: httpx.AsyncClient, admin: Headers
) -> None:
    document = await opened(client, admin, "topics", TOPIC)
    document["topic"]["lessons"] = [LESSON_2, LESSON_1]
    assert (await save(client, admin, "topics", TOPIC, document)).status_code == 200
    listed = [entry["id"] for entry in (await course(client))["topics"][0]["lessons"]]
    assert listed == [LESSON_2, LESSON_1]

    document = await opened(client, admin, "topics", TOPIC)
    document["topic"]["lessons"] = [LESSON_1]
    assert (
        "not added or removed"
        in problems(await save(client, admin, "topics", TOPIC, document))[0]["message"]
    )

    draft = await new_document(client, admin, "topic", "harmony")
    await save(client, admin, "topics", "harmony", {"topic": draft})
    document = await opened(client, admin, "course", "")
    assert document["course"]["topics"] == [TOPIC, "harmony"]
    document["course"]["topics"] = ["harmony", TOPIC]
    document["course"]["title"]["$t"]["en"] = "Solfeggio from scratch"
    assert (await save(client, admin, "course", "", document)).status_code == 200
    tree = (await client.get(EDITOR, headers=admin)).json()
    assert [topic["id"] for topic in tree["topics"]] == ["harmony", TOPIC]
    assert (await course(client))["title"] == "Solfeggio from scratch"

    for change in ({"topics": [TOPIC]}, {"locales": ["en"]}, {"defaultLocale": "ru"}, {"id": "x"}):
        document = await opened(client, admin, "course", "")
        document["course"].update(change)
        assert problems(await save(client, admin, "course", "", document)), change


async def test_steps_can_be_removed_and_renamed(
    client: httpx.AsyncClient, admin: Headers, auth: Headers
) -> None:
    # A learner has read to the end of the lesson and started its last practice.
    last = len((await lesson(client, LESSON_1))["steps"]) - 1
    position = f"{API}/progress/lessons/{LESSON_1}/position"
    assert (await client.put(position, headers=auth, json={"stepIndex": last})).status_code == 204
    target = {"kind": "practice", "targetId": f"{LESSON_1}/dictation"}
    attempt = (await client.post(f"{API}/attempts", headers=auth, json=target)).json()

    document = await opened(client, admin, "lessons", LESSON_1)
    steps = document["lesson"]["steps"]
    assert steps[-1]["id"] == "dictation"
    document["lesson"]["steps"] = [{**steps[0], "id": "the-staff"}, *steps[1:-1]]
    assert (await save(client, admin, "lessons", LESSON_1, document)).status_code == 200

    shown = [step["id"] for step in (await lesson(client, LESSON_1))["steps"]]
    assert shown[0] == "the-staff" and "dictation" not in shown
    # Nothing the learner has is broken: the position is kept, the attempt goes on,
    # and only starting that practice anew is no longer possible.
    progress = (await client.get(f"{API}/progress", headers=auth)).json()
    assert progress["lessons"][LESSON_1]["lastStep"] == last
    kept = await client.get(f"{API}/attempts/{attempt['id']}", headers=auth)
    assert kept.status_code == 200 and kept.json()["items"] == attempt["items"]
    again = await client.post(f"{API}/attempts", headers=auth, json={**target, "restart": True})
    assert again.status_code == 404


# ------------------------------------------------- replicas and running attempts


async def test_every_replica_picks_up_an_edit(
    app: FastAPI, client: httpx.AsyncClient, admin: Headers
) -> None:
    # Two more processes sharing the database: one checks rarely, one on every request.
    patient = ContentProvider(app.state.db, refresh_seconds=3600)
    eager = ContentProvider(app.state.db, refresh_seconds=0)
    old = (await patient.get()).version
    assert (await eager.get()).version == old

    document = await opened(client, admin, "lessons", LESSON_1)
    document["lesson"]["title"]["$t"]["en"] = "Edited elsewhere"
    new = (await save(client, admin, "lessons", LESSON_1, document)).json()["contentVersion"]
    assert new != old

    assert (await eager.get()).lesson_out(LESSON_1, "en").title == "Edited elsewhere"
    assert (await patient.get()).version == old  # still within its refresh interval
    assert (await patient.get(fresh=True)).version == new


async def test_a_request_can_ask_a_replica_to_catch_up(
    app: FastAPI, client: httpx.AsyncClient, admin: Headers, monkeypatch: pytest.MonkeyPatch
) -> None:
    lesson_url = f"{API}/content/lessons/{LESSON_1}?lang=en"
    behind = ContentProvider(app.state.db, refresh_seconds=3600)
    await behind.get()
    document = await opened(client, admin, "lessons", LESSON_1)
    document["lesson"]["title"]["$t"]["en"] = "Edited elsewhere"
    assert (await save(client, admin, "lessons", LESSON_1, document)).status_code == 200

    # From here on this process plays a replica that has not noticed the edit yet.
    monkeypatch.setattr(app.state, "content", behind)
    assert (await client.get(lesson_url)).json()["title"] == "Notes on the staff"
    # An admin's browser asks for the latest, and gets it without waiting.
    asked = await client.get(lesson_url, headers={"Cache-Control": "no-cache"})
    assert asked.json()["title"] == "Edited elsewhere"
    assert (await client.get(lesson_url)).json()["title"] == "Edited elsewhere"  # caught up


async def test_an_attempt_in_progress_keeps_its_questions(
    client: httpx.AsyncClient, admin: Headers, auth: Headers
) -> None:
    target = {"kind": "practice", "targetId": f"{LESSON_1}/g-line-question"}
    attempt = (await client.post(f"{API}/attempts", headers=auth, json=target)).json()
    assert attempt["items"][0]["exercise"]["prompt"]["text"].startswith("In the treble clef")

    document = await opened(client, admin, "lessons", LESSON_1)
    quiz = next(s for s in document["lesson"]["steps"] if s["id"] == "g-line-question")
    quiz["exercise"]["prompt"]["$t"]["en"] = "Where does G sit?"  # reworded: same key
    quiz["exercise"]["data"]["options"] = quiz["exercise"]["data"]["options"][:2]  # fewer options
    assert (await save(client, admin, "lessons", LESSON_1, document)).status_code == 200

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


async def test_admin_account_is_the_first_one(client: httpx.AsyncClient, admin: Headers) -> None:
    me = (await client.get(f"{API}/users/me", headers=admin)).json()
    assert (me["email"], me["role"]) == (ADMIN_EMAIL, "admin")
    assert (await register(client, "later@example.com")) != admin
