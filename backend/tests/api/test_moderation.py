"""Moderation: any admin reports, an admin with the permission decides, a block can be lifted."""

from __future__ import annotations

import uuid
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.auth.models import RefreshToken, User
from app.content.catalog_store import CourseRow
from app.core.db import Database
from app.moderation.models import ModerationCase
from tests.conftest import LEARNER_EMAIL, PASSWORD, ROOT_EMAIL, new_client, register

pytestmark = pytest.mark.db

API = "/api/v1"
MOD = f"{API}/moderation"
STUDIO = f"{API}/authoring"
COURSE = "solfeggio-basics"
LESSON_1 = "notes-on-the-staff"
Headers = dict[str, str]

USERS = "moderation.users.decide"
CONTENT = "moderation.content.decide"


async def account_id(client: httpx.AsyncClient, headers: Headers) -> str:
    key: str = (await client.get(f"{API}/users/me", headers=headers)).json()["id"]
    return key


async def make_admin(
    app: FastAPI, client: httpx.AsyncClient, root: Headers, email: str, *permissions: str
) -> Headers:
    """An admin with exactly these permissions; none makes an ordinary admin."""
    async with new_client(app) as browser:
        headers = await register(browser, email)
    key = await account_id(client, headers)
    roles = await client.put(
        f"{API}/access/users/{key}/roles", headers=root, json={"roles": ["student", "admin"]}
    )
    assert roles.status_code == 200, roles.text
    if permissions:
        granted = await client.put(
            f"{API}/access/users/{key}/permissions",
            headers=root,
            json={"permissions": list(permissions)},
        )
        assert granted.status_code == 200, granted.text
    return headers


@pytest.fixture
async def admin(app: FastAPI, client: httpx.AsyncClient, root: Headers) -> Headers:
    """An ordinary admin: the role, no permissions."""
    return await make_admin(app, client, root, "admin@example.com")


@pytest.fixture
async def user_moderator(app: FastAPI, client: httpx.AsyncClient, root: Headers) -> Headers:
    return await make_admin(app, client, root, "users-mod@example.com", USERS)


@pytest.fixture
async def content_moderator(app: FastAPI, client: httpx.AsyncClient, root: Headers) -> Headers:
    return await make_admin(app, client, root, "content-mod@example.com", CONTENT)


@pytest.fixture
async def teacher(app: FastAPI, client: httpx.AsyncClient) -> Headers:
    async with new_client(app) as browser:
        return await register(browser, "teacher@example.com", role="teacher")


async def report(
    client: httpx.AsyncClient, headers: Headers, kind: str, key: str, reason: str = "Looks wrong"
) -> httpx.Response:
    return await client.post(
        f"{MOD}/cases",
        headers=headers,
        json={"targetKind": kind, "targetId": key, "reason": reason},
    )


async def decide(
    client: httpx.AsyncClient,
    headers: Headers,
    case_id: str,
    decision: str,
    note: str | None = None,
) -> httpx.Response:
    return await client.post(
        f"{MOD}/cases/{case_id}/decision",
        headers=headers,
        json={"decision": decision, "note": note},
    )


async def private_course(
    client: httpx.AsyncClient, teacher: Headers, key: str = "my-course"
) -> None:
    created = await client.post(
        f"{STUDIO}/courses",
        headers=teacher,
        json={"id": key, "locales": ["en"], "defaultLocale": "en", "title": {"en": "Mine"}},
    )
    assert created.status_code == 201, created.text


async def hub(client: httpx.AsyncClient, headers: Headers) -> set[str]:
    page = (await client.get(f"{API}/catalog", headers=headers)).json()
    return {item["id"] for item in page["items"]}


# ------------------------------------------------------------------ who may do what


async def test_moderation_is_for_admins(
    client: httpx.AsyncClient, auth: Headers, teacher: Headers
) -> None:
    for headers in (auth, teacher):
        for method, url, body in [
            ("GET", f"{MOD}/cases", None),
            ("GET", f"{MOD}/users", None),
            ("POST", f"{MOD}/cases", {"targetKind": "course", "targetId": COURSE, "reason": "why"}),
        ]:
            refused = await client.request(method, url, headers=headers, json=body)
            assert refused.status_code == 403, (method, url)
            assert refused.json()["error"]["code"] == "admin_required"
    assert (await client.get(f"{MOD}/cases")).status_code == 401


async def test_an_ordinary_admin_reports_but_does_not_decide(
    client: httpx.AsyncClient, admin: Headers, auth: Headers
) -> None:
    learner = await account_id(client, auth)
    opened = await report(client, admin, "user", learner, "Spam in the name")
    assert opened.status_code == 201, opened.text
    case = opened.json()
    assert (case["status"], case["decision"], case["canDecide"]) == ("open", None, False)
    assert case["target"] == {
        "kind": "user",
        "id": learner,
        "label": "Anna",
        "owner": None,
        "email": LEARNER_EMAIL,
        "blocked": False,
        "exists": True,
    }
    assert case["submittedBy"]["name"] == "Anna" and case["reason"] == "Spam in the name"

    for decision in ("block", "dismiss"):
        refused = await decide(client, admin, case["id"], decision)
        assert refused.status_code == 403
        assert refused.json()["error"]["code"] == "permission_required"
    lift = await client.post(f"{MOD}/blocks/user/{learner}/lift", headers=admin, json={})
    assert lift.status_code == 403
    # Nothing happened to the account.
    assert (await client.get(f"{API}/users/me", headers=auth)).status_code == 200


async def test_each_permission_decides_only_its_own_kind_of_case(
    client: httpx.AsyncClient,
    admin: Headers,
    auth: Headers,
    user_moderator: Headers,
    content_moderator: Headers,
) -> None:
    about_user = (await report(client, admin, "user", await account_id(client, auth))).json()
    about_course = (await report(client, admin, "course", COURSE)).json()

    assert (await decide(client, content_moderator, about_user["id"], "dismiss")).status_code == 403
    assert (await decide(client, user_moderator, about_course["id"], "dismiss")).status_code == 403
    # Each sees in the list which cases are theirs to decide.
    seen = (await client.get(f"{MOD}/cases", headers=user_moderator)).json()["items"]
    assert {case["target"]["kind"]: case["canDecide"] for case in seen} == {
        "user": True,
        "course": False,
    }
    assert (await decide(client, user_moderator, about_user["id"], "dismiss")).status_code == 200
    assert (
        await decide(client, content_moderator, about_course["id"], "dismiss")
    ).status_code == 200


async def test_root_decides_everything_without_being_given_a_permission(
    client: httpx.AsyncClient, root: Headers, admin: Headers, auth: Headers
) -> None:
    about_user = (await report(client, admin, "user", await account_id(client, auth))).json()
    about_course = (await report(client, admin, "course", COURSE)).json()
    for case in (about_user, about_course):
        decided = await decide(client, root, case["id"], "dismiss", "Nothing wrong here")
        assert decided.status_code == 200
        assert (decided.json()["status"], decided.json()["decision"]) == ("resolved", "dismiss")
        assert decided.json()["decidedBy"]["name"] == "Root"
        assert decided.json()["note"] == "Nothing wrong here"


# ------------------------------------------------------------------------------ users


async def test_blocking_a_user_ends_their_sessions_at_once(
    app: FastAPI, client: httpx.AsyncClient, admin: Headers, user_moderator: Headers
) -> None:
    async with new_client(app) as browser:
        learner = await register(browser, "eve@example.com")  # the browser holds its cookie
        key = await account_id(client, learner)
        case = (await report(client, admin, "user", key, "Abuse")).json()
        blocked = await decide(client, user_moderator, case["id"], "block", "Abusive behaviour")
        assert blocked.json()["target"]["blocked"] is True

        # The token issued before is refused on the very next request...
        refused = await browser.get(f"{API}/users/me", headers=learner)
        assert refused.status_code == 403
        assert refused.json()["error"]["code"] == "account_blocked"
        # ...there is no session left to renew, and no new one can be opened.
        assert (await browser.post(f"{API}/auth/refresh")).status_code == 401
        again = await browser.post(
            f"{API}/auth/login", json={"email": "eve@example.com", "password": PASSWORD}
        )
        assert again.status_code == 403 and again.json()["error"]["code"] == "account_blocked"
    database: Database = app.state.db
    async with database.session_factory() as session:
        user = await session.get(User, uuid.UUID(key))
        assert user is not None and user.blocked_reason == "Abusive behaviour"
        tokens = await session.scalars(select(RefreshToken).where(RefreshToken.user_id == user.id))
        assert list(tokens) == []


async def test_a_block_can_be_lifted_and_the_history_shows_it(
    app: FastAPI, client: httpx.AsyncClient, admin: Headers, user_moderator: Headers
) -> None:
    async with new_client(app) as browser:
        learner = await register(browser, "eve@example.com")
    key = await account_id(client, learner)
    case = (await report(client, admin, "user", key)).json()
    await decide(client, user_moderator, case["id"], "block")
    # Without a note, the reason of the report is what the account is told.
    listed = (await client.get(f"{MOD}/users", headers=admin, params={"q": "eve"})).json()
    assert listed["items"][0]["blocked"] and listed["items"][0]["blockedReason"] == "Looks wrong"

    lifted = await client.post(
        f"{MOD}/blocks/user/{key}/lift", headers=user_moderator, json={"note": "Appeal accepted"}
    )
    assert lifted.status_code == 200
    assert (lifted.json()["decision"], lifted.json()["note"]) == ("lift", "Appeal accepted")
    assert lifted.json()["target"]["blocked"] is False
    async with new_client(app) as browser:
        back = await browser.post(
            f"{API}/auth/login", json={"email": "eve@example.com", "password": PASSWORD}
        )
        assert back.status_code == 200

    history = (await client.get(f"{MOD}/cases", headers=admin, params={"kind": "user"})).json()
    assert [entry["decision"] for entry in history["items"]] == ["lift", "block"]
    again = await client.post(f"{MOD}/blocks/user/{key}/lift", headers=user_moderator, json={})
    assert again.status_code == 409 and again.json()["error"]["code"] == "not_blocked"


async def test_who_cannot_be_reported(
    client: httpx.AsyncClient, root: Headers, admin: Headers, user_moderator: Headers, auth: Headers
) -> None:
    root_id = await account_id(client, root)
    untouchable = await report(client, admin, "user", root_id)
    assert untouchable.status_code == 403
    assert untouchable.json()["error"]["code"] == "root_immutable"
    own = await report(client, admin, "user", await account_id(client, admin))
    assert own.status_code == 409 and own.json()["error"]["code"] == "own_account"
    for unknown in (str(uuid.uuid4()), "not-an-id"):
        assert (await report(client, admin, "user", unknown)).status_code == 404
    # Root is not offered for reporting either.
    emails = {
        item["email"] for item in (await client.get(f"{MOD}/users", headers=admin)).json()["items"]
    }
    assert ROOT_EMAIL not in emails and LEARNER_EMAIL in emails

    learner = await account_id(client, auth)
    case = (await report(client, admin, "user", learner)).json()
    await decide(client, user_moderator, case["id"], "block")
    already = await report(client, admin, "user", learner)
    assert already.status_code == 409 and already.json()["error"]["code"] == "already_blocked"


# ---------------------------------------------------------------------------- content


async def test_reported_content_stays_available_until_it_is_decided(
    client: httpx.AsyncClient, admin: Headers, content_moderator: Headers, auth: Headers
) -> None:
    opened = await report(client, admin, "course", COURSE, "Wrong notation")
    assert opened.status_code == 201
    case = opened.json()
    assert case["target"]["label"] == "Solfeggio: the basics"
    assert case["target"]["owner"]["name"] == "FiftyMinutesLearn"
    # Under review nothing has been decided: learners go on as before.
    assert COURSE in await hub(client, auth)
    assert (await client.get(f"{API}/content/courses/{COURSE}", headers=auth)).status_code == 200

    dismissed = await decide(client, content_moderator, case["id"], "dismiss")
    assert dismissed.json()["target"]["blocked"] is False
    assert COURSE in await hub(client, auth)


async def test_blocked_content_is_closed_to_everyone_but_its_author(
    client: httpx.AsyncClient,
    admin: Headers,
    content_moderator: Headers,
    auth: Headers,
    author: Headers,
) -> None:
    case = (await report(client, admin, "course", COURSE)).json()
    blocked = await decide(client, content_moderator, case["id"], "block", "Copied material")
    assert blocked.json()["target"]["blocked"] is True

    assert COURSE not in await hub(client, auth)
    assert (await client.get(f"{API}/content/courses/{COURSE}", headers=auth)).status_code == 404
    started = await client.post(
        f"{API}/attempts", headers=auth, json={"kind": "lesson_test", "targetId": LESSON_1}
    )
    assert started.status_code == 404
    # Decided: the moderator's reading access ended with the case.
    closed = await client.get(f"{API}/content/courses/{COURSE}", headers=content_moderator)
    assert closed.status_code == 404

    # The author still has it, is told why, can edit it, and cannot unblock it by publishing.
    tree = (await client.get(f"{STUDIO}/courses/{COURSE}", headers=author)).json()
    assert tree["publication"] == {
        "visibility": "public",
        "archived": False,
        "moderationState": "blocked",
        "moderationNote": "Copied material",
    }
    await client.put(
        f"{STUDIO}/courses/{COURSE}/publication", headers=author, json={"visibility": "public"}
    )
    assert COURSE not in await hub(client, auth)

    lifted = await client.post(
        f"{MOD}/blocks/course/{COURSE}/lift", headers=content_moderator, json={}
    )
    assert lifted.status_code == 200 and lifted.json()["decision"] == "lift"
    assert COURSE in await hub(client, auth)
    tree = (await client.get(f"{STUDIO}/courses/{COURSE}", headers=author)).json()
    assert (tree["publication"]["moderationState"], tree["publication"]["moderationNote"]) == (
        "ok",
        None,
    )


async def test_a_lesson_of_a_course_stands_for_its_course(
    client: httpx.AsyncClient, admin: Headers
) -> None:
    opened = (await report(client, admin, "lesson", LESSON_1)).json()
    assert (opened["target"]["kind"], opened["target"]["id"]) == ("course", COURSE)
    # Reporting the course itself, or another of its lessons, joins the same case.
    for kind, key in (("course", COURSE), ("lesson", "rhythm-and-intervals")):
        again = await report(client, admin, kind, key, "Another reason")
        assert again.json()["id"] == opened["id"]
        assert again.json()["reason"] == "Looks wrong"
    cases = (await client.get(f"{MOD}/cases", headers=admin, params={"status": "open"})).json()
    assert len(cases["items"]) == 1


async def test_private_content_is_read_by_a_moderator_only_while_its_case_is_open(
    app: FastAPI,
    client: httpx.AsyncClient,
    teacher: Headers,
    admin: Headers,
    content_moderator: Headers,
    root: Headers,
) -> None:
    await private_course(client, teacher)
    url = f"{API}/content/courses/my-course"
    # Private: no admin sees it, so no admin can report it. It does not exist for them.
    for headers in (admin, content_moderator, root):
        assert (await client.get(url, headers=headers)).status_code == 404
        assert (await report(client, headers, "course", "my-course")).status_code == 404

    # It becomes a case while public, and its author takes it private meanwhile.
    publication = f"{STUDIO}/courses/my-course/publication"
    await client.put(publication, headers=teacher, json={"visibility": "public"})
    case = (await report(client, admin, "course", "my-course")).json()
    await client.put(publication, headers=teacher, json={"visibility": "private"})

    # Whoever may decide can still read it, to decide; an ordinary admin cannot.
    assert (await client.get(url, headers=content_moderator)).status_code == 200
    assert (await client.get(url, headers=root)).status_code == 200
    assert (await client.get(url, headers=admin)).status_code == 404
    # Reading is all: a moderator does not edit what they review.
    edit = await client.get(f"{STUDIO}/courses/my-course", headers=content_moderator)
    assert edit.status_code == 403

    await decide(client, content_moderator, case["id"], "dismiss")
    assert (await client.get(url, headers=content_moderator)).status_code == 404


# ------------------------------------------------------------------------- the cases


async def test_a_case_is_decided_once(
    client: httpx.AsyncClient, admin: Headers, content_moderator: Headers
) -> None:
    case = (await report(client, admin, "course", COURSE)).json()
    assert (await decide(client, content_moderator, case["id"], "dismiss")).status_code == 200
    again = await decide(client, content_moderator, case["id"], "block")
    assert again.status_code == 409 and again.json()["error"]["code"] == "case_closed"
    assert (await decide(client, content_moderator, str(uuid.uuid4()), "block")).status_code == 404
    invalid = await decide(client, content_moderator, case["id"], "lift")
    assert invalid.status_code == 422

    # Once decided, the same thing can be reported anew.
    assert (await report(client, admin, "course", COURSE)).json()["id"] != case["id"]


async def test_cases_are_listed_newest_first_and_can_be_filtered_and_paged(
    client: httpx.AsyncClient, admin: Headers, auth: Headers, root: Headers
) -> None:
    first = (await report(client, admin, "course", COURSE, "First")).json()
    second = (await report(client, admin, "user", await account_id(client, auth), "Second")).json()
    await decide(client, root, first["id"], "dismiss")

    everything = (await client.get(f"{MOD}/cases", headers=admin)).json()
    assert [case["id"] for case in everything["items"]] == [second["id"], first["id"]]
    still_open = await client.get(f"{MOD}/cases", headers=admin, params={"status": "open"})
    assert [case["id"] for case in still_open.json()["items"]] == [second["id"]]
    courses = await client.get(f"{MOD}/cases", headers=admin, params={"kind": "course"})
    assert [case["id"] for case in courses.json()["items"]] == [first["id"]]

    page = (await client.get(f"{MOD}/cases", headers=admin, params={"limit": 1})).json()
    assert [case["id"] for case in page["items"]] == [second["id"]] and page["nextCursor"] == "1"
    rest = await client.get(f"{MOD}/cases", headers=admin, params={"limit": 1, "cursor": 1})
    assert [case["id"] for case in rest.json()["items"]] == [first["id"]]
    assert rest.json()["nextCursor"] is None
    one = await client.get(f"{MOD}/cases/{first['id']}", headers=admin)
    assert one.json()["decision"] == "dismiss"


async def test_the_database_keeps_one_open_case_per_target(
    app: FastAPI, client: httpx.AsyncClient, admin: Headers
) -> None:
    await report(client, admin, "course", COURSE)
    database: Database = app.state.db
    async with database.session_factory() as session:
        session.add(ModerationCase(target_kind="course", target_id=COURSE, reason="again"))
        with pytest.raises(IntegrityError, match="uq_moderation_cases_one_open"):
            await session.commit()
    async with database.session_factory() as session:
        # A resolved case must say how it was resolved.
        session.add(
            ModerationCase(target_kind="course", target_id="x", reason="r", status="resolved")
        )
        with pytest.raises(IntegrityError, match="open_means_undecided"):
            await session.commit()
    async with database.session_factory() as session:
        course = await session.get(CourseRow, COURSE)
        assert course is not None and course.moderation_state == "under_review"


async def test_users_can_be_searched_for_reporting(
    app: FastAPI, client: httpx.AsyncClient, admin: Headers, auth: Headers
) -> None:
    for name in ("carl", "bea"):
        async with new_client(app) as browser:
            await register(browser, f"{name}@example.com")
    found = (await client.get(f"{MOD}/users", headers=admin, params={"q": "CARL"})).json()
    assert [item["email"] for item in found["items"]] == ["carl@example.com"]
    assert found["items"][0]["openCase"] is None and found["items"][0]["blocked"] is False

    case = (await report(client, admin, "user", found["items"][0]["id"])).json()
    again = (await client.get(f"{MOD}/users", headers=admin, params={"q": "carl"})).json()
    assert again["items"][0]["openCase"] == case["id"]

    first: dict[str, Any] = (
        await client.get(f"{MOD}/users", headers=admin, params={"limit": 2})
    ).json()
    assert len(first["items"]) == 2 and first["nextCursor"] == first["items"][-1]["email"]
    second = await client.get(
        f"{MOD}/users", headers=admin, params={"limit": 2, "cursor": first["nextCursor"]}
    )
    assert second.json()["items"][0]["email"] > first["items"][-1]["email"]
