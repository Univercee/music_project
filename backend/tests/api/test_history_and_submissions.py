"""History of runs, sending results to teachers, and the teacher's inbox."""

from __future__ import annotations

import uuid
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.attempts.hooks import finish_hooks, on_finished
from app.attempts.models import Attempt
from app.core.db import Database
from app.submissions.models import Submission
from app.submissions.service import send_to_author
from tests.conftest import new_client, register, solution_for

pytestmark = pytest.mark.db

API = "/api/v1"
STUDIO = f"{API}/authoring"
COURSE = "solfeggio-basics"
LESSON_1 = "notes-on-the-staff"
TOPIC = "notation-basics"
Headers = dict[str, str]


async def me(client: httpx.AsyncClient, headers: Headers) -> str:
    key: str = (await client.get(f"{API}/users/me", headers=headers)).json()["id"]
    return key


async def take(
    app: FastAPI,
    client: httpx.AsyncClient,
    headers: Headers,
    target: str,
    *,
    kind: str = "lesson_test",
    correct: bool = True,
) -> dict[str, Any]:
    """Run a test to the end, answering everything right or nothing at all."""
    started = await client.post(
        f"{API}/attempts", headers=headers, json={"kind": kind, "targetId": target, "restart": True}
    )
    assert started.status_code == 200, started.text
    attempt = started.json()
    if correct:
        for item in attempt["items"]:
            answered = await client.post(
                f"{API}/attempts/{attempt['id']}/answers",
                headers=headers,
                json={
                    "itemIndex": item["index"],
                    "answer": await solution_for(app, attempt["id"], item["index"]),
                },
            )
            assert answered.status_code == 200, answered.text
    finished = await client.post(f"{API}/attempts/{attempt['id']}/finish", headers=headers)
    assert finished.status_code == 200, finished.text
    result: dict[str, Any] = finished.json()
    return result


def write(node: Any) -> Any:
    if isinstance(node, dict):
        if "$t" in node:
            return {"$t": dict.fromkeys(node["$t"], "Private lesson")}
        return {key: write(value) for key, value in node.items()}
    return [write(item) for item in node] if isinstance(node, list) else node


async def private_lesson(
    client: httpx.AsyncClient, teacher: Headers, key: str = "my-lesson"
) -> None:
    templates = (
        await client.get(f"{STUDIO}/templates", headers=teacher, params={"locales": ["en"]})
    ).json()
    saved = await client.put(
        f"{STUDIO}/lessons/{key}",
        headers=teacher,
        json={
            "locales": ["en"],
            "defaultLocale": "en",
            "lesson": write({**templates["lesson"], "id": key}),
        },
    )
    assert saved.status_code == 200, saved.text


async def join(client: httpx.AsyncClient, teacher: Headers, student: Headers) -> None:
    code = (await client.post(f"{API}/teaching/invites", headers=teacher, json={})).json()["code"]
    assert (await client.post(f"{API}/invites/{code}/accept", headers=student)).status_code == 200


async def share(client: httpx.AsyncClient, teacher: Headers, key: str, student: Headers) -> None:
    shared = await client.put(
        f"{API}/teaching/grants/lesson/{key}",
        headers=teacher,
        json={"studentIds": [await me(client, student)]},
    )
    assert shared.status_code == 200, shared.text


async def sent(client: httpx.AsyncClient, headers: Headers, attempt_id: str) -> dict[str, Any]:
    response = await client.get(f"{API}/attempts/{attempt_id}/submissions", headers=headers)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def inbox(client: httpx.AsyncClient, teacher: Headers, **params: Any) -> dict[str, Any]:
    response = await client.get(f"{API}/teaching/inbox", headers=teacher, params=params)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


@pytest.fixture
async def teacher(app: FastAPI, client: httpx.AsyncClient) -> Headers:
    async with new_client(app) as browser:
        return await register(browser, "teacher@example.com", role="teacher")


@pytest.fixture
async def colleague(app: FastAPI, client: httpx.AsyncClient) -> Headers:
    async with new_client(app) as browser:
        return await register(browser, "colleague@example.com", role="teacher")


# --------------------------------------------------------------------------- history


async def test_every_run_of_a_lesson_is_kept(
    app: FastAPI, client: httpx.AsyncClient, auth: Headers
) -> None:
    failed = await take(app, client, auth, LESSON_1, correct=False)
    passed = await take(app, client, auth, LESSON_1)
    again = await take(app, client, auth, LESSON_1)

    page = (await client.get(f"{API}/attempts", headers=auth)).json()
    # Three runs of the same lesson: three lines, the latest first.
    assert [item["id"] for item in page["items"]] == [again["id"], passed["id"], failed["id"]]
    assert page["nextCursor"] is None
    first = page["items"][-1]
    assert first == {
        "id": failed["id"],
        "kind": "lesson_test",
        "targetId": LESSON_1,
        "title": "Notes on the staff",
        "rootKind": "course",
        "rootId": COURSE,
        "score": 0.0,
        "passed": False,
        "passScore": 0.8,
        "itemCount": 10,
        "startedAt": first["startedAt"],
        "finishedAt": first["finishedAt"],
    }
    assert [item["passed"] for item in page["items"]] == [True, True, False]
    # Each can be opened again, with every answer and solution.
    review = (await client.get(f"{API}/attempts/{failed['id']}", headers=auth)).json()
    assert review["status"] == "finished" and len(review["items"]) == 10


async def test_history_lists_only_what_was_finished_and_graded(
    app: FastAPI, client: httpx.AsyncClient, auth: Headers
) -> None:
    # Practice is not a test, an open test is not finished, a replaced one never was.
    await client.post(
        f"{API}/attempts",
        headers=auth,
        json={"kind": "practice", "targetId": f"{LESSON_1}/read-notes"},
    )
    await client.post(
        f"{API}/attempts", headers=auth, json={"kind": "lesson_test", "targetId": LESSON_1}
    )
    assert (await client.get(f"{API}/attempts", headers=auth)).json()["items"] == []
    done = await take(app, client, auth, LESSON_1)  # restarts: the open one is abandoned
    listed = (await client.get(f"{API}/attempts", headers=auth)).json()["items"]
    assert [item["id"] for item in listed] == [done["id"]]


async def test_history_is_filtered_paged_and_titled_in_the_readers_language(
    app: FastAPI, client: httpx.AsyncClient, author: Headers
) -> None:
    # The author of the course may take anything in it, in any order.
    await take(app, client, author, LESSON_1)
    check = await take(app, client, author, TOPIC, kind="topic_check")
    await take(app, client, author, "rhythm-and-intervals")

    checks = await client.get(f"{API}/attempts", headers=author, params={"kind": "topic_check"})
    assert [item["id"] for item in checks.json()["items"]] == [check["id"]]
    assert checks.json()["items"][0]["title"] == "Basics of music notation"
    one = await client.get(f"{API}/attempts", headers=author, params={"targetId": LESSON_1})
    assert [item["targetId"] for item in one.json()["items"]] == [LESSON_1]

    russian = await client.get(f"{API}/attempts", headers=author, params={"lang": "ru"})
    assert {item["title"] for item in russian.json()["items"]} == {
        "Ноты на нотном стане",
        "Основы нотной записи",
        "Длительности, ритм и первые интервалы",
    }
    page = (await client.get(f"{API}/attempts", headers=author, params={"limit": 2})).json()
    assert len(page["items"]) == 2 and page["nextCursor"] == "2"
    rest = await client.get(f"{API}/attempts", headers=author, params={"limit": 2, "cursor": 2})
    assert len(rest.json()["items"]) == 1 and rest.json()["nextCursor"] is None


async def test_history_is_ones_own(
    app: FastAPI, client: httpx.AsyncClient, auth: Headers, teacher: Headers
) -> None:
    attempt = await take(app, client, auth, LESSON_1)
    assert (await client.get(f"{API}/attempts", headers=teacher)).json()["items"] == []
    assert (await client.get(f"{API}/attempts/{attempt['id']}", headers=teacher)).status_code == 404
    assert (await client.get(f"{API}/attempts")).status_code == 401


# ------------------------------------------------------- private: sent by itself


async def test_a_result_of_private_content_goes_to_its_author_by_itself(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    await join(client, teacher, auth)
    await private_lesson(client, teacher)
    await share(client, teacher, "my-lesson", auth)
    attempt = await take(app, client, auth, "my-lesson")

    where = await sent(client, auth, attempt["id"])
    assert where["automatic"] is True and where["canSend"] is False
    [submission] = where["sent"]
    assert submission["mode"] == "auto" and submission["teacher"]["name"] == "Anna"
    assert submission["teacher"]["id"] == await me(client, teacher)

    received = await inbox(client, teacher)
    assert received["unreviewed"] == 1
    [item] = received["items"]
    assert item["student"]["id"] == await me(client, auth) and item["mode"] == "auto"
    assert item["attempt"]["title"] == "Private lesson" and item["attempt"]["passed"] is True
    assert (item["attempt"]["rootKind"], item["attempt"]["rootId"]) == ("lesson", "my-lesson")

    # It is not the student's to pass on to someone else.
    forward = await client.post(
        f"{API}/attempts/{attempt['id']}/submissions",
        headers=auth,
        json={"teacherIds": [await me(client, teacher)]},
    )
    assert forward.status_code == 409
    assert forward.json()["error"]["code"] == "sent_automatically"


async def test_every_run_of_a_private_lesson_is_sent(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    await join(client, teacher, auth)
    await private_lesson(client, teacher)
    await share(client, teacher, "my-lesson", auth)
    first = await take(app, client, auth, "my-lesson", correct=False)
    second = await take(app, client, auth, "my-lesson")

    received = (await inbox(client, teacher))["items"]
    assert [item["attempt"]["id"] for item in received] == [second["id"], first["id"]]
    assert [item["attempt"]["passed"] for item in received] == [True, False]
    # Finishing an attempt twice does not send it twice.
    again = await client.post(f"{API}/attempts/{second['id']}/finish", headers=auth)
    assert again.status_code == 200
    assert len((await inbox(client, teacher))["items"]) == 2


async def test_the_author_taking_their_own_test_sends_nothing(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers
) -> None:
    await private_lesson(client, teacher)
    attempt = await take(app, client, teacher, "my-lesson")
    assert (await inbox(client, teacher))["items"] == []
    where = await sent(client, teacher, attempt["id"])
    assert where == {"automatic": False, "canSend": False, "sent": []}


async def test_practice_is_not_sent(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    await join(client, teacher, auth)
    await private_lesson(client, teacher)
    await share(client, teacher, "my-lesson", auth)
    lesson = (await client.get(f"{API}/content/lessons/my-lesson", headers=auth)).json()
    assert all(step["kind"] == "theory" for step in lesson["steps"])  # the template has none
    assert (await inbox(client, teacher))["items"] == []


async def test_the_result_and_its_submission_are_saved_together_or_not_at_all(
    app: FastAPI,
    client: httpx.AsyncClient,
    teacher: Headers,
    auth: Headers,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert send_to_author in finish_hooks()
    on_finished(send_to_author)
    assert finish_hooks().count(send_to_author) == 1  # registering twice does nothing

    await join(client, teacher, auth)
    await private_lesson(client, teacher)
    await share(client, teacher, "my-lesson", auth)
    started = await client.post(
        f"{API}/attempts", headers=auth, json={"kind": "lesson_test", "targetId": "my-lesson"}
    )
    attempt_id = started.json()["id"]

    async def broken(*_: Any) -> None:
        raise RuntimeError("the hook failed")

    monkeypatch.setattr("app.attempts.service.finish_hooks", lambda: (send_to_author, broken))
    with pytest.raises(RuntimeError, match="the hook failed"):
        await client.post(f"{API}/attempts/{attempt_id}/finish", headers=auth)
    monkeypatch.undo()

    database: Database = app.state.db
    async with database.session_factory() as session:
        attempt = await session.get(Attempt, uuid.UUID(attempt_id))
        assert attempt is not None and attempt.status == "in_progress"  # not half-finished
        assert list(await session.scalars(select(Submission))) == []
    # Nothing was lost: it can be finished, and is then sent.
    assert (
        await client.post(f"{API}/attempts/{attempt_id}/finish", headers=auth)
    ).status_code == 200
    assert len((await inbox(client, teacher))["items"]) == 1


# ---------------------------------------------------------- public: sent by choice


async def test_a_result_of_public_content_is_sent_to_chosen_teachers(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, colleague: Headers, auth: Headers
) -> None:
    await join(client, teacher, auth)
    await join(client, colleague, auth)
    attempt = await take(app, client, auth, LESSON_1)

    # Public: nothing is sent unless the student says so.
    assert await sent(client, auth, attempt["id"]) == {
        "automatic": False,
        "canSend": True,
        "sent": [],
    }
    assert (await inbox(client, teacher))["items"] == []

    url = f"{API}/attempts/{attempt['id']}/submissions"
    first = await client.post(url, headers=auth, json={"teacherIds": [await me(client, teacher)]})
    assert first.status_code == 200
    assert [entry["mode"] for entry in first.json()["sent"]] == ["manual"]
    assert len((await inbox(client, teacher))["items"]) == 1
    assert (await inbox(client, colleague))["items"] == []

    # Sending to both: the one who has it gets no second copy.
    both = await client.post(
        url,
        headers=auth,
        json={"teacherIds": [await me(client, teacher), await me(client, colleague)]},
    )
    assert len(both.json()["sent"]) == 2
    assert len((await inbox(client, teacher))["items"]) == 1
    assert len((await inbox(client, colleague))["items"]) == 1

    mine = (await client.get(f"{API}/me/submissions", headers=auth)).json()
    assert {entry["attemptId"] for entry in mine} == {attempt["id"]}
    assert {entry["sent"]["teacher"]["id"] for entry in mine} == {
        await me(client, teacher),
        await me(client, colleague),
    }


async def test_a_result_is_sent_to_ones_own_teachers_only(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, colleague: Headers, auth: Headers
) -> None:
    await join(client, teacher, auth)
    attempt = await take(app, client, auth, LESSON_1)
    url = f"{API}/attempts/{attempt['id']}/submissions"
    stranger = await me(client, colleague)

    refused = await client.post(
        url, headers=auth, json={"teacherIds": [await me(client, teacher), stranger]}
    )
    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "not_your_teacher"
    assert refused.json()["error"]["details"] == {"teacherIds": [stranger]}
    # Nothing was sent to anyone, the teacher who is theirs included.
    assert (await inbox(client, teacher))["items"] == []
    assert (await client.post(url, headers=auth, json={"teacherIds": []})).status_code == 422


async def test_only_ones_own_finished_test_can_be_sent(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    await join(client, teacher, auth)
    body = {"teacherIds": [await me(client, teacher)]}
    open_test = (
        await client.post(
            f"{API}/attempts", headers=auth, json={"kind": "lesson_test", "targetId": LESSON_1}
        )
    ).json()
    unfinished = await client.post(
        f"{API}/attempts/{open_test['id']}/submissions", headers=auth, json=body
    )
    assert unfinished.status_code == 409 and unfinished.json()["error"]["code"] == "not_finished"
    assert (await sent(client, auth, open_test["id"]))["canSend"] is False

    practice = (
        await client.post(
            f"{API}/attempts",
            headers=auth,
            json={"kind": "practice", "targetId": f"{LESSON_1}/g-line-question"},
        )
    ).json()
    not_a_test = await client.post(
        f"{API}/attempts/{practice['id']}/submissions", headers=auth, json=body
    )
    assert not_a_test.status_code == 409

    # Somebody else's attempt does not exist for the asker.
    foreign = await take(app, client, teacher, LESSON_1, correct=False)
    for method in ("GET", "POST"):
        response = await client.request(
            method, f"{API}/attempts/{foreign['id']}/submissions", headers=auth, json=body
        )
        assert response.status_code == 404


# --------------------------------------------------------------------------- the inbox


async def test_a_teacher_reads_a_received_result_and_answers_it(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    await join(client, teacher, auth)
    attempt = await take(app, client, auth, LESSON_1)
    await client.post(
        f"{API}/attempts/{attempt['id']}/submissions",
        headers=auth,
        json={"teacherIds": [await me(client, teacher)]},
    )
    [item] = (await inbox(client, teacher))["items"]
    url = f"{API}/teaching/inbox/{item['id']}"

    detail = (await client.get(url, headers=teacher)).json()
    assert detail["item"]["id"] == item["id"]
    # Every question with the student's answer and the solution, as the student sees it.
    assert detail["attempt"]["id"] == attempt["id"] and len(detail["attempt"]["items"]) == 10
    assert all(entry["result"]["revealed"] for entry in detail["attempt"]["items"])
    russian = await client.get(url, headers=teacher, params={"lang": "ru"})
    assert russian.json()["item"]["attempt"]["title"] == "Ноты на нотном стане"

    reviewed = await client.patch(
        url, headers=teacher, json={"reviewed": True, "comment": "  Well done  "}
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["reviewedAt"] is not None and reviewed.json()["comment"] == "Well done"
    assert (await inbox(client, teacher))["unreviewed"] == 0
    assert (await inbox(client, teacher, reviewed="false"))["items"] == []
    assert len((await inbox(client, teacher, reviewed="true"))["items"]) == 1

    # The student sees the answer with the attempt.
    [entry] = (await sent(client, auth, attempt["id"]))["sent"]
    assert entry["comment"] == "Well done" and entry["reviewedAt"] is not None
    # A comment alone leaves the mark as it is; the mark can be taken back.
    await client.patch(url, headers=teacher, json={"comment": ""})
    back = await client.patch(url, headers=teacher, json={"reviewed": False})
    assert back.json()["reviewedAt"] is None and back.json()["comment"] is None


async def test_the_inbox_is_the_teachers_own(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, colleague: Headers, auth: Headers
) -> None:
    await join(client, teacher, auth)
    attempt = await take(app, client, auth, LESSON_1)
    await client.post(
        f"{API}/attempts/{attempt['id']}/submissions",
        headers=auth,
        json={"teacherIds": [await me(client, teacher)]},
    )
    [item] = (await inbox(client, teacher))["items"]
    url = f"{API}/teaching/inbox/{item['id']}"

    # Another teacher was not sent it: it does not exist for them, to read or to mark.
    assert (await client.get(url, headers=colleague)).status_code == 404
    assert (await client.patch(url, headers=colleague, json={"reviewed": True})).status_code == 404
    assert (await inbox(client, colleague))["items"] == []
    # A student has no inbox, and being sent an attempt opens nothing but that attempt.
    assert (await client.get(f"{API}/teaching/inbox", headers=auth)).status_code == 403
    assert (await client.get(f"{API}/attempts/{attempt['id']}", headers=teacher)).status_code == 404
    other = await take(app, client, auth, LESSON_1)
    assert (await client.get(f"{API}/attempts/{other['id']}", headers=teacher)).status_code == 404


async def test_the_inbox_can_be_narrowed_to_one_student_and_paged(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    async with new_client(app) as browser:
        other = await register(browser, "other@example.com")
    for student in (auth, other):
        await join(client, teacher, student)
        for _ in range(2):
            attempt = await take(app, client, student, LESSON_1, correct=False)
            await client.post(
                f"{API}/attempts/{attempt['id']}/submissions",
                headers=student,
                json={"teacherIds": [await me(client, teacher)]},
            )
    everything = await inbox(client, teacher)
    assert len(everything["items"]) == 4 and everything["unreviewed"] == 4
    one = await inbox(client, teacher, studentId=await me(client, other))
    assert {item["student"]["id"] for item in one["items"]} == {await me(client, other)}
    assert len(one["items"]) == 2

    page = await inbox(client, teacher, limit=3)
    assert len(page["items"]) == 3 and page["nextCursor"] == "3"
    rest = await inbox(client, teacher, limit=3, cursor=3)
    assert len(rest["items"]) == 1 and rest["nextCursor"] is None


async def test_the_database_sends_an_attempt_to_a_teacher_once(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    await join(client, teacher, auth)
    attempt = await take(app, client, auth, LESSON_1)
    database: Database = app.state.db
    row = {
        "attempt_id": uuid.UUID(attempt["id"]),
        "student_id": uuid.UUID(await me(client, auth)),
        "teacher_id": uuid.UUID(await me(client, teacher)),
    }
    async with database.session_factory() as session:
        session.add(Submission(**row, mode="manual"))
        await session.commit()
    async with database.session_factory() as session:
        session.add(Submission(**row, mode="auto"))
        with pytest.raises(IntegrityError, match="uq_submissions_attempt_id"):
            await session.commit()
    async with database.session_factory() as session:
        session.add(Submission(**{**row, "teacher_id": row["student_id"]}, mode="by hand"))
        with pytest.raises(IntegrityError, match="known_mode"):
            await session.commit()
