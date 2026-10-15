"""Public lessons without an account: read by anybody, done as a guest, carried into the
account that the same browser signs in to or registers (app/auth/guests.py)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select, update

from app.attempts.models import Attempt
from app.auth import hooks
from app.auth.models import RefreshToken, User
from app.auth.service import AuthService
from app.core.authz import ROLE_GUEST
from app.core.db import Database, utcnow
from tests.api.test_attempts_and_progress import LESSON_1, LESSON_2, TOPIC, pass_assessment
from tests.conftest import (
    COURSE,
    LEARNER_EMAIL,
    PASSWORD,
    ROOT_EMAIL,
    ROOT_PASSWORD,
    confirm,
    new_client,
    private_lesson,
    register,
    sign_in,
)

pytestmark = pytest.mark.db

API = "/api/v1"
Headers = dict[str, str]


async def guest(client: httpx.AsyncClient, locale: str = "en") -> tuple[Headers, dict[str, Any]]:
    """Ask for a guest session, as the lesson player does before the first answer."""
    response = await client.post(f"{API}/auth/guest", json={"locale": locale})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return {"Authorization": f"Bearer {body['accessToken']}"}, body["user"]


async def count_guests(app: FastAPI) -> int:
    database: Database = app.state.db
    async with database.session_factory() as session:
        found = await session.scalar(
            select(func.count()).select_from(User).where(User.role == ROLE_GUEST)
        )
        return int(found or 0)


async def course_progress(client: httpx.AsyncClient, headers: Headers | None = None) -> Any:
    response = await client.get(f"{API}/progress/{COURSE}", headers=headers or {})
    assert response.status_code == 200, response.text
    return response.json()


# ----------------------------------------------------------------------- reading


async def test_a_visitor_starts_a_course_at_its_beginning(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    state = await course_progress(client)
    assert state["lessons"][LESSON_1] == {
        "status": "not_started",
        "unlocked": True,
        "lastStep": 0,
        "bestScore": None,
    }
    assert not state["lessons"][LESSON_2]["unlocked"]
    assert not state["topics"][TOPIC]["checkUnlocked"]
    lesson = await client.get(f"{API}/progress/{LESSON_1}")
    assert lesson.json()["unlocked"] is True
    # Reading leaves nothing behind.
    assert await count_guests(app) == 0


async def test_a_visitor_sees_only_what_is_public(app: FastAPI, client: httpx.AsyncClient) -> None:
    async with new_client(app) as browser:
        teacher = await register(browser, "teacher@example.com", role="teacher")
        hidden = await private_lesson(browser, teacher)
    response = await client.get(f"{API}/content/{hidden}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "lesson_not_found"
    assert (await client.get(f"{API}/progress/{hidden}")).status_code == 404
    catalog = (await client.get(f"{API}/catalog")).json()
    assert hidden not in [item["id"] for item in catalog["items"]]


# ------------------------------------------------------------------------ guests


async def test_a_guest_takes_a_course_in_order(app: FastAPI, client: httpx.AsyncClient) -> None:
    headers, user = await guest(client, "ru")
    assert user["role"] == ROLE_GUEST and user["handle"] is None and user["locale"] == "ru"

    locked = await client.post(
        f"{API}/attempts", headers=headers, json={"kind": "lesson_test", "targetId": LESSON_2}
    )
    assert locked.json()["error"]["code"] == "locked"

    result = await pass_assessment(app, client, headers, "lesson_test", LESSON_1)
    assert result["passed"]
    await pass_assessment(app, client, headers, "lesson_test", LESSON_2)
    state = await course_progress(client, headers)
    assert state["lessons"][LESSON_1]["status"] == "completed"
    assert state["topics"][TOPIC]["checkUnlocked"]
    check = await pass_assessment(app, client, headers, "topic_check", TOPIC)
    assert check["passed"]

    position = await client.put(
        f"{API}/progress/{LESSON_1}/position", headers=headers, json={"stepIndex": 1}
    )
    assert position.status_code == 204


async def test_asking_again_keeps_the_session_the_browser_has(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    _, first = await guest(client)
    _, again = await guest(client)
    assert again["id"] == first["id"]
    assert await count_guests(app) == 1

    # An account is never swapped for a guest: this is not a way to sign out.
    async with new_client(app) as browser:
        await register(browser)
        _, user = await guest(browser)
        assert user["role"] == "student" and user["email"] == LEARNER_EMAIL
    assert await count_guests(app) == 1


async def test_a_guest_asks_from_the_page_only(client: httpx.AsyncClient) -> None:
    response = await client.post(
        f"{API}/auth/guest", json={}, headers={"Origin": "https://elsewhere.example"}
    )
    assert response.json()["error"]["code"] == "bad_origin"


async def test_what_needs_an_account(app: FastAPI, client: httpx.AsyncClient) -> None:
    headers, _ = await guest(client)
    await pass_assessment(app, client, headers, "lesson_test", LESSON_1)

    history = await client.get(f"{API}/attempts", headers=headers)
    assert history.json()["error"]["code"] == "account_required"
    renamed = await client.patch(
        f"{API}/users/me", headers=headers, json={"displayName": "Somebody"}
    )
    assert renamed.json()["error"]["code"] == "account_required"
    language = await client.patch(f"{API}/users/me", headers=headers, json={"locale": "zh"})
    assert language.status_code == 200 and language.json()["locale"] == "zh"
    # What is kept in an account (tests/test_guest_routes.py lists every route).
    for path in ("/me/submissions", "/catalog/shared"):
        response = await client.get(f"{API}{path}", headers=headers)
        assert response.json()["error"]["code"] == "account_required", path
    # What needs a role or a permission, which no guest has.
    for method, path in (
        ("GET", "/me/teachers"),
        ("POST", "/teaching/invites"),
        ("GET", "/authoring"),
        ("GET", "/moderation/cases"),
        ("POST", "/auth/dev-session"),
    ):
        response = await client.request(method, f"{API}{path}", headers=headers)
        assert response.status_code == 403, path

    # Nobody manages guests: root does not see them among the accounts.
    async with new_client(app) as browser:
        await confirm(browser, app, ROOT_EMAIL)
        root = await sign_in(browser, ROOT_EMAIL, ROOT_PASSWORD)
        accounts = (await browser.get(f"{API}/access/users", headers=root)).json()
    assert ROLE_GUEST not in {item["role"] for item in accounts["items"]}


async def test_a_guest_is_nobody_to_report(app: FastAPI, client: httpx.AsyncClient) -> None:
    _, user = await guest(client)
    async with new_client(app) as browser:
        await confirm(browser, app, ROOT_EMAIL)
        root = await sign_in(browser, ROOT_EMAIL, ROOT_PASSWORD)
        listed = (await browser.get(f"{API}/moderation/users", headers=root)).json()
        assert user["id"] not in {item["id"] for item in listed["items"]}
        reported = await browser.post(
            f"{API}/moderation/cases",
            headers=root,
            json={"targetKind": "user", "targetId": user["id"], "reason": "spam"},
        )
    assert reported.status_code == 404, reported.text


# ------------------------------------------------------------------ carried over


async def test_signing_in_carries_what_the_guest_did(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    async with new_client(app) as browser:
        await register(browser)
    headers, _ = await guest(client)
    await pass_assessment(app, client, headers, "lesson_test", LESSON_1)

    account = await sign_in(client, LEARNER_EMAIL, PASSWORD)
    state = await course_progress(client, account)
    assert state["lessons"][LESSON_1]["status"] == "completed"
    assert state["lessons"][LESSON_2]["unlocked"]
    history = (await client.get(f"{API}/attempts", headers=account)).json()
    assert [item["targetId"] for item in history["items"]] == [LESSON_1]
    assert await count_guests(app) == 0
    # The guest's session went with it.
    assert (await client.get(f"{API}/users/me", headers=headers)).status_code == 401


async def test_registering_carries_what_the_guest_did(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    headers, _ = await guest(client)
    await pass_assessment(app, client, headers, "lesson_test", LESSON_1)
    # The same browser registers and opens the mailed link: register() does both.
    account = await register(client)
    assert (await course_progress(client, account))["lessons"][LESSON_1]["status"] == "completed"
    assert await count_guests(app) == 0


async def test_a_merge_that_fails_does_not_keep_anybody_out(
    app: FastAPI, client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with new_client(app) as browser:
        await register(browser)
    headers, _ = await guest(client)
    await pass_assessment(app, client, headers, "lesson_test", LESSON_1)

    async def broken(*_: Any) -> None:
        raise RuntimeError("a module could not move its rows")

    monkeypatch.setattr(hooks, "_merge_hooks", [*hooks.merge_hooks(), broken])
    account = await sign_in(client, LEARNER_EMAIL, PASSWORD)
    me = await client.get(f"{API}/users/me", headers=account)
    assert me.json()["email"] == LEARNER_EMAIL
    # Nothing moved, nothing was lost: the guest is as it was.
    assert (await course_progress(client, account))["lessons"][LESSON_1]["status"] == "not_started"
    assert await count_guests(app) == 1


async def test_another_browser_carries_nothing(app: FastAPI, client: httpx.AsyncClient) -> None:
    async with new_client(app) as browser:
        headers, _ = await guest(browser)
        await pass_assessment(app, browser, headers, "lesson_test", LESSON_1)
    account = await register(client)
    assert (await course_progress(client, account))["lessons"][LESSON_1]["status"] == "not_started"
    assert await count_guests(app) == 1


async def test_carrying_over_keeps_the_further_of_both(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    practice = {"kind": "practice", "targetId": f"{LESSON_1}/{await first_practice_step(client)}"}
    async with new_client(app) as browser:
        account = await register(browser)
        await pass_assessment(app, browser, account, "lesson_test", LESSON_1)
        mine = (await browser.post(f"{API}/attempts", headers=account, json=practice)).json()

    headers, _ = await guest(client)
    await client.put(f"{API}/progress/{LESSON_1}/position", headers=headers, json={"stepIndex": 2})
    theirs = (await client.post(f"{API}/attempts", headers=headers, json=practice)).json()
    assert theirs["id"] != mine["id"]

    account = await sign_in(client, LEARNER_EMAIL, PASSWORD)
    lesson = (await client.get(f"{API}/progress/{LESSON_1}", headers=account)).json()
    # Completed by the account, further along by the guest: both are kept.
    assert lesson["status"] == "completed" and lesson["bestScore"] == 1.0
    assert lesson["lastStep"] == 2
    # One open attempt per target: the account's.
    resumed = (await client.post(f"{API}/attempts", headers=account, json=practice)).json()
    assert resumed["id"] == mine["id"]
    database: Database = app.state.db
    async with database.session_factory() as session:
        assert await session.get(Attempt, theirs["id"]) is None


async def first_practice_step(client: httpx.AsyncClient) -> str:
    lesson = (await client.get(f"{API}/content/{LESSON_1}")).json()
    return next(step["id"] for step in lesson["steps"] if step["kind"] == "practice")


# ----------------------------------------------------------------------- forgotten


async def test_guests_nobody_uses_are_removed(
    app: FastAPI, client: httpx.AsyncClient, settings: Any
) -> None:
    headers, idle = await guest(client)
    await pass_assessment(app, client, headers, "lesson_test", LESSON_1)
    async with new_client(app) as browser:
        _, active = await guest(browser)

    database: Database = app.state.db
    long_ago = utcnow() - timedelta(days=settings.guest_ttl_days + 1)
    async with database.session_factory() as session, session.begin():
        for user_id in (idle["id"], active["id"]):
            await session.execute(
                update(User).where(User.id == user_id).values(created_at=long_ago)
            )
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == idle["id"])
            .values(created_at=long_ago)
        )

    async with database.session_factory() as session:
        service = AuthService(session, settings, app.state.mailer)
        # Removing unfinished registrations leaves guests alone: they are not waiting for mail.
        assert await service.purge_expired_registrations() == 0
        assert await service.purge_idle_guests() == 1
    async with database.session_factory() as session:
        assert await session.get(User, idle["id"]) is None
        assert await session.get(User, active["id"]) is not None
        assert not list(await session.scalars(select(Attempt).where(Attempt.user_id == idle["id"])))
