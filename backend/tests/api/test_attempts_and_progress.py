from __future__ import annotations

import asyncio
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.content.repository import ContentBundle
from tests.conftest import COURSE, register, solution_for

pytestmark = pytest.mark.db

API = "/api/v1"
# Lessons and topics are named by their address: author/course/lesson.
LESSON_1 = f"{COURSE}/notes-on-the-staff"
LESSON_2 = f"{COURSE}/rhythm-and-intervals"
TOPIC = f"{COURSE}/notation-basics"
Headers = dict[str, str]


async def start(
    client: httpx.AsyncClient, auth: Headers, kind: str, target: str, **extra: Any
) -> httpx.Response:
    return await client.post(
        f"{API}/attempts", headers=auth, json={"kind": kind, "targetId": target, **extra}
    )


async def answer(
    client: httpx.AsyncClient,
    auth: Headers,
    attempt_id: str,
    index: int,
    payload: dict[str, Any],
    key: str | None = None,
) -> httpx.Response:
    headers = {**auth, **({"Idempotency-Key": key} if key else {})}
    return await client.post(
        f"{API}/attempts/{attempt_id}/answers",
        headers=headers,
        json={"itemIndex": index, "answer": payload},
    )


async def pass_assessment(
    app: FastAPI, client: httpx.AsyncClient, auth: Headers, kind: str, target: str
) -> dict[str, Any]:
    """Answer every unanswered item correctly and finish."""
    attempt = (await start(client, auth, kind, target)).json()
    for item in attempt["items"]:
        if item["result"] is not None:
            continue
        correct = await solution_for(app, attempt["id"], item["index"])
        response = await answer(client, auth, attempt["id"], item["index"], correct)
        assert response.status_code == 200, response.text
    finished = await client.post(f"{API}/attempts/{attempt['id']}/finish", headers=auth)
    assert finished.status_code == 200, finished.text
    result: dict[str, Any] = finished.json()
    return result


async def progress(client: httpx.AsyncClient, auth: Headers) -> dict[str, Any]:
    result: dict[str, Any] = (await client.get(f"{API}/progress/{COURSE}", headers=auth)).json()
    return result


# ---------------------------------------------------------------------- practice


async def test_practice_gives_immediate_feedback(
    app: FastAPI, client: httpx.AsyncClient, auth: Headers
) -> None:
    attempt = (await start(client, auth, "practice", f"{LESSON_1}/read-notes")).json()
    assert attempt["feedback"] == "immediate" and len(attempt["items"]) == 6
    first = attempt["items"][0]
    assert first["result"] is None
    assert first["exercise"]["type"] == "note-identify"
    assert first["exercise"]["response"]["kind"] == "choice"

    correct = await solution_for(app, attempt["id"], 0)
    wrong_choice = next(
        option["id"]
        for option in first["exercise"]["response"]["options"]
        if option["id"] not in correct["selected"]
    )
    wrong = (
        await answer(client, auth, attempt["id"], 0, {"kind": "choice", "selected": [wrong_choice]})
    ).json()["result"]
    assert wrong["revealed"] and not wrong["correct"] and wrong["solution"] == correct

    # Practice may be retried.
    retry = (await answer(client, auth, attempt["id"], 0, correct)).json()["result"]
    assert retry["correct"] and retry["tries"] == 2


async def test_starting_again_resumes_the_same_attempt(
    app: FastAPI, client: httpx.AsyncClient, auth: Headers
) -> None:
    target = f"{LESSON_1}/read-notes"
    first = (await start(client, auth, "practice", target)).json()
    await answer(client, auth, first["id"], 0, await solution_for(app, first["id"], 0))

    resumed = (await start(client, auth, "practice", target)).json()
    assert resumed["id"] == first["id"]
    assert resumed["items"][0]["result"]["correct"]
    assert [i["exercise"] for i in resumed["items"]] == [i["exercise"] for i in first["items"]]

    restarted = (await start(client, auth, "practice", target, restart=True)).json()
    assert restarted["id"] != first["id"]
    assert all(item["result"] is None for item in restarted["items"])
    old = (await client.get(f"{API}/attempts/{first['id']}", headers=auth)).json()
    assert old["status"] == "abandoned"


async def test_concurrent_starts_create_one_attempt(
    client: httpx.AsyncClient, auth: Headers
) -> None:
    responses = await asyncio.gather(
        *(start(client, auth, "practice", f"{LESSON_1}/write-notes") for _ in range(5))
    )
    assert {response.status_code for response in responses} == {200}
    assert len({response.json()["id"] for response in responses}) == 1


async def test_answers_are_idempotent(
    app: FastAPI, client: httpx.AsyncClient, auth: Headers
) -> None:
    attempt = (await start(client, auth, "practice", f"{LESSON_1}/read-notes")).json()
    correct = await solution_for(app, attempt["id"], 0)
    first = await answer(client, auth, attempt["id"], 0, correct, key="key-1")
    replay = await answer(client, auth, attempt["id"], 0, correct, key="key-1")
    assert first.json() == replay.json()
    assert replay.json()["result"]["tries"] == 1


async def test_invalid_answers_are_rejected(client: httpx.AsyncClient, auth: Headers) -> None:
    attempt = (await start(client, auth, "practice", f"{LESSON_1}/write-notes")).json()
    wrong_kind = await answer(client, auth, attempt["id"], 0, {"kind": "choice", "selected": ["C"]})
    assert wrong_kind.status_code == 422
    assert wrong_kind.json()["error"]["code"] == "invalid_answer"

    malformed = await answer(client, auth, attempt["id"], 0, {"kind": "notes", "notes": ["H9"]})
    assert malformed.status_code == 422

    out_of_range = await answer(client, auth, attempt["id"], 99, {"kind": "notes", "notes": ["C4"]})
    assert out_of_range.json()["error"]["code"] == "item_not_found"


async def test_attempts_are_private(client: httpx.AsyncClient, auth: Headers, app: FastAPI) -> None:
    attempt = (await start(client, auth, "practice", f"{LESSON_1}/read-notes")).json()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as other:
        intruder = await register(other, "eve@example.com")
        response = await other.get(f"{API}/attempts/{attempt['id']}", headers=intruder)
    assert response.status_code == 404


async def test_unknown_targets(client: httpx.AsyncClient, auth: Headers) -> None:
    assert (await start(client, auth, "practice", f"{LESSON_1}/nope")).status_code == 404
    assert (await start(client, auth, "practice", f"{LESSON_1}/staff")).status_code == 404
    for missing in (f"{COURSE}/nope", "nobody/solfeggio-basics/notes-on-the-staff", "anna/-/nope"):
        assert (await start(client, auth, "lesson_test", missing)).status_code == 404
    # A target is an address; what is not shaped like one is not looked up at all.
    for malformed in ("nope", "notes-on-the-staff", f"{LESSON_1}/a/b", "../etc/passwd"):
        assert (await start(client, auth, "lesson_test", malformed)).status_code == 422


# --------------------------------------------------------------- tests and unlocking


async def test_new_learner_progress(client: httpx.AsyncClient, auth: Headers) -> None:
    state = await progress(client, auth)
    assert state["lessons"][LESSON_1] == {
        "status": "not_started",
        "unlocked": True,
        "lastStep": 0,
        "bestScore": None,
    }
    assert not state["lessons"][LESSON_2]["unlocked"]
    assert state["topics"][TOPIC]["unlocked"] and not state["topics"][TOPIC]["checkUnlocked"]


async def test_locked_content_cannot_be_started(client: httpx.AsyncClient, auth: Headers) -> None:
    for kind, target in [
        ("lesson_test", LESSON_2),
        ("practice", f"{LESSON_2}/tap-the-rhythm"),
        ("topic_check", TOPIC),
    ]:
        response = await start(client, auth, kind, target)
        assert response.status_code == 403, (kind, target)
        assert response.json()["error"]["code"] == "locked"


async def test_test_results_stay_hidden_until_finish(
    app: FastAPI, client: httpx.AsyncClient, auth: Headers
) -> None:
    attempt = (await start(client, auth, "lesson_test", LESSON_1)).json()
    assert attempt["feedback"] == "on_finish" and len(attempt["items"]) == 10

    correct = await solution_for(app, attempt["id"], 0)
    hidden = (await answer(client, auth, attempt["id"], 0, correct)).json()["result"]
    assert hidden == {
        "answer": correct,
        "tries": 1,
        "revealed": False,
        "score": None,
        "correct": None,
        "solution": None,
        "details": None,
    }
    # Nothing has been revealed, so the answer may still be changed.
    assert (await answer(client, auth, attempt["id"], 0, correct)).json()["result"]["tries"] == 2


async def test_passing_the_test_unlocks_the_next_lesson(
    app: FastAPI, client: httpx.AsyncClient, auth: Headers
) -> None:
    result = await pass_assessment(app, client, auth, "lesson_test", LESSON_1)
    assert result["status"] == "finished" and result["passed"] and result["score"] == 1.0
    assert all(item["result"]["revealed"] and item["result"]["correct"] for item in result["items"])

    state = await progress(client, auth)
    assert state["lessons"][LESSON_1]["status"] == "completed"
    assert state["lessons"][LESSON_1]["bestScore"] == 1.0
    assert state["lessons"][LESSON_2]["unlocked"]
    assert not state["topics"][TOPIC]["checkUnlocked"]

    # A finished attempt is closed for answers, and finishing again changes nothing.
    late = await answer(client, auth, result["id"], 0, await solution_for(app, result["id"], 0))
    assert late.json()["error"]["code"] == "attempt_closed"
    again = await client.post(f"{API}/attempts/{result['id']}/finish", headers=auth)
    assert again.json()["score"] == 1.0


async def test_failing_keeps_the_next_lesson_locked_and_retakes_differ(
    client: httpx.AsyncClient, auth: Headers
) -> None:
    first = (await start(client, auth, "lesson_test", LESSON_1)).json()
    failed = (await client.post(f"{API}/attempts/{first['id']}/finish", headers=auth)).json()
    assert failed["score"] == 0.0 and failed["passed"] is False

    state = await progress(client, auth)
    assert state["lessons"][LESSON_1]["status"] == "in_progress"
    assert state["lessons"][LESSON_1]["bestScore"] == 0.0
    assert not state["lessons"][LESSON_2]["unlocked"]

    retake = (await start(client, auth, "lesson_test", LESSON_1)).json()
    assert retake["id"] != first["id"] and retake["status"] == "in_progress"


async def test_a_worse_retake_never_lowers_progress(
    app: FastAPI, client: httpx.AsyncClient, auth: Headers
) -> None:
    await pass_assessment(app, client, auth, "lesson_test", LESSON_1)
    retake = (await start(client, auth, "lesson_test", LESSON_1)).json()
    await client.post(f"{API}/attempts/{retake['id']}/finish", headers=auth)

    state = await progress(client, auth)
    assert state["lessons"][LESSON_1]["status"] == "completed"
    assert state["lessons"][LESSON_1]["bestScore"] == 1.0
    assert state["lessons"][LESSON_2]["unlocked"]


async def test_topic_check_flow(app: FastAPI, client: httpx.AsyncClient, auth: Headers) -> None:
    await pass_assessment(app, client, auth, "lesson_test", LESSON_1)
    await pass_assessment(app, client, auth, "lesson_test", LESSON_2)
    state = await progress(client, auth)
    assert state["topics"][TOPIC]["checkUnlocked"]
    assert state["topics"][TOPIC]["status"] == "in_progress"

    check = (await start(client, auth, "topic_check", TOPIC)).json()
    assert check["feedback"] == "immediate" and len(check["items"]) == 11
    correct = await solution_for(app, check["id"], 0)
    graded = (await answer(client, auth, check["id"], 0, correct)).json()["result"]
    assert graded["revealed"] and graded["correct"]
    # The solution was shown, so the item is final.
    second_try = await answer(client, auth, check["id"], 0, correct)
    assert second_try.status_code == 409
    assert second_try.json()["error"]["code"] == "already_answered"

    result = await pass_assessment(app, client, auth, "topic_check", TOPIC)
    assert result["passed"]
    assert (await progress(client, auth))["topics"][TOPIC]["status"] == "completed"


async def test_prompts_follow_the_requested_language(
    client: httpx.AsyncClient, auth: Headers
) -> None:
    target = f"{LESSON_1}/g-line-question"
    english = (await start(client, auth, "practice", target)).json()
    russian = (
        await client.post(
            f"{API}/attempts",
            headers=auth,
            params={"lang": "ru"},
            json={"kind": "practice", "targetId": target},
        )
    ).json()
    assert english["id"] == russian["id"]
    assert english["items"][0]["exercise"]["prompt"]["text"].startswith("In the treble clef")
    assert russian["items"][0]["exercise"]["prompt"]["text"].startswith("На какой линейке")
    options = russian["items"][0]["exercise"]["response"]["options"]
    assert options[1] == {"id": "second", "text": "На второй линейке", "music": None}


# ---------------------------------------------------------------------- position


async def test_position_only_moves_forward(
    client: httpx.AsyncClient, auth: Headers, bundle: ContentBundle
) -> None:
    url = f"{API}/progress/{LESSON_1}/position"
    for step in (3, 1, 2):
        response = await client.put(url, headers=auth, json={"stepIndex": step})
        assert response.status_code == 204
    state = await progress(client, auth)
    assert state["lessons"][LESSON_1]["lastStep"] == 3
    assert state["lessons"][LESSON_1]["status"] == "in_progress"

    beyond = await client.put(url, headers=auth, json={"stepIndex": 400})
    assert beyond.status_code == 204
    # Held at the last step of the lesson.
    last = len(bundle.lessons["notes-on-the-staff"].steps) - 1
    assert (await progress(client, auth))["lessons"][LESSON_1]["lastStep"] == last

    locked = await client.put(
        f"{API}/progress/{LESSON_2}/position", headers=auth, json={"stepIndex": 1}
    )
    assert locked.status_code == 403
