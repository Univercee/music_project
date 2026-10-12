"""Teaching: invitations, the teacher-student link, and sharing private content."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.auth.deps import get_app_settings
from app.auth.hooks import role_hooks
from app.content.grants import AccessGrant
from app.core.config import Settings
from app.core.db import Database, utcnow
from app.teaching.models import TeacherInvite, TeacherStudent
from app.teaching.service import links_follow_the_role
from scripts.roles import set_role
from tests.conftest import (
    COURSE,
    OFFICIAL_HANDLE,
    new_client,
    private_course,
    private_lesson,
    register,
)

pytestmark = pytest.mark.db

API = "/api/v1"
STUDIO = f"{API}/authoring"
Headers = dict[str, str]


async def me(client: httpx.AsyncClient, headers: Headers) -> str:
    key: str = (await client.get(f"{API}/users/me", headers=headers)).json()["id"]
    return key


async def invite(client: httpx.AsyncClient, teacher: Headers) -> dict[str, Any]:
    response = await client.post(f"{API}/teaching/invites", headers=teacher)
    assert response.status_code == 201, response.text
    created: dict[str, Any] = response.json()
    return created


async def join(client: httpx.AsyncClient, teacher: Headers, student: Headers) -> None:
    code = (await invite(client, teacher))["code"]
    accepted = await client.post(f"{API}/invites/{code}/accept", headers=student)
    assert accepted.status_code == 200, accepted.text


# What `private_lesson` and `private_course` make for the teacher of these tests.
MY_LESSON = "teacher/-/my-lesson"
MY_COURSE = "teacher/my-course"


def publication(address: str) -> str:
    """Where the author sets who sees a course or a lesson that stands alone."""
    handle, _, rest = address.partition("/")
    if rest.startswith("-/"):
        return f"{STUDIO}/{handle}/-/lessons/{rest[2:]}/publication"
    return f"{STUDIO}/{address}/publication"


async def share(
    client: httpx.AsyncClient, teacher: Headers, address: str, *students: str
) -> httpx.Response:
    """Give students access to a course or to a lesson that stands alone."""
    return await client.put(
        f"{API}/teaching/grants/{address}", headers=teacher, json={"studentIds": list(students)}
    )


async def shared_with(client: httpx.AsyncClient, headers: Headers) -> list[str]:
    items = (await client.get(f"{API}/catalog/shared", headers=headers)).json()
    return [item["id"] for item in items]


@pytest.fixture
async def teacher(app: FastAPI, client: httpx.AsyncClient) -> Headers:
    async with new_client(app) as browser:
        return await register(browser, "teacher@example.com", role="teacher")


@pytest.fixture
async def colleague(app: FastAPI, client: httpx.AsyncClient) -> Headers:
    async with new_client(app) as browser:
        return await register(browser, "colleague@example.com", role="teacher")


# ------------------------------------------------------------------------ invitations


async def test_a_student_joins_a_teacher_through_an_invitation(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    created = await invite(client, teacher)
    code = created["code"]
    assert sorted(created) == ["code", "createdAt", "expiresAt"] and len(code) == 12
    made, expires = (datetime.fromisoformat(created[key]) for key in ("createdAt", "expiresAt"))
    assert expires - made == timedelta(days=7)

    preview = (await client.get(f"{API}/invites/{code}", headers=auth)).json()
    assert preview == {
        "teacher": {"id": await me(client, teacher), "name": "Anna"},
        "joined": False,
    }
    accepted = await client.post(f"{API}/invites/{code}/accept", headers=auth)
    assert accepted.status_code == 200
    assert accepted.json()["id"] == await me(client, teacher)

    [student] = (await client.get(f"{API}/teaching/students", headers=teacher)).json()
    assert (student["id"], student["email"]) == (await me(client, auth), "anna@example.com")
    [mine] = (await client.get(f"{API}/me/teachers", headers=auth)).json()
    assert mine["id"] == await me(client, teacher) and mine["name"] == "Anna"
    # It is spent: the teacher no longer has it to give, and it opens nothing again.
    database: Database = app.state.db
    async with database.session_factory() as session:
        spent = await session.get(TeacherInvite, code)
        assert spent is not None and spent.accepted_at is not None
        assert str(spent.accepted_by) == await me(client, auth)
    assert (await client.get(f"{API}/teaching/invites", headers=teacher)).json() == []
    assert (await client.get(f"{API}/invites/{code}", headers=auth)).status_code == 404
    assert len((await client.get(f"{API}/teaching/students", headers=teacher)).json()) == 1


async def test_an_invitation_works_for_one_student_once(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    async with new_client(app) as browser:
        late = await register(browser, "late@example.com")
    code = (await invite(client, teacher))["code"]
    assert (await client.get(f"{API}/invites/{code}", headers=late)).status_code == 200
    assert (await client.post(f"{API}/invites/{code}/accept", headers=auth)).status_code == 200

    # Whoever had the same link is told what anybody with a dead link is told.
    for method, url in (("GET", f"{API}/invites/{code}"), ("POST", f"{API}/invites/{code}/accept")):
        refused = await client.request(method, url, headers=late)
        assert refused.status_code == 404, method
        assert refused.json()["error"]["code"] == "invite_not_found"
    assert (await client.get(f"{API}/me/teachers", headers=late)).json() == []
    [student] = (await client.get(f"{API}/teaching/students", headers=teacher)).json()
    assert student["id"] == await me(client, auth)
    # Used, so there is nothing left of it to revoke.
    assert (
        await client.delete(f"{API}/teaching/invites/{code}", headers=teacher)
    ).status_code == 404


async def test_a_student_of_the_teacher_does_not_spend_another_invitation(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    await join(client, teacher, auth)
    code = (await invite(client, teacher))["code"]
    assert (await client.get(f"{API}/invites/{code}", headers=auth)).json()["joined"] is True
    assert (await client.post(f"{API}/invites/{code}/accept", headers=auth)).status_code == 200
    assert len((await client.get(f"{API}/teaching/students", headers=teacher)).json()) == 1

    # It is still there for the student it was meant for.
    [listed] = (await client.get(f"{API}/teaching/invites", headers=teacher)).json()
    assert listed["code"] == code
    async with new_client(app) as browser:
        other = await register(browser, "other@example.com")
    assert (await client.post(f"{API}/invites/{code}/accept", headers=other)).status_code == 200
    assert len((await client.get(f"{API}/teaching/students", headers=teacher)).json()) == 2


async def test_two_students_racing_for_one_invitation_do_not_both_join(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    async with new_client(app) as browser:
        other = await register(browser, "other@example.com")
    code = (await invite(client, teacher))["code"]
    answers = await asyncio.gather(
        *(client.post(f"{API}/invites/{code}/accept", headers=who) for who in (auth, other))
    )
    assert sorted(answer.status_code for answer in answers) == [200, 404]
    assert len((await client.get(f"{API}/teaching/students", headers=teacher)).json()) == 1


async def test_the_time_an_invitation_works_is_a_setting(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers
) -> None:
    assert Settings().invite_ttl_days == 7
    app.dependency_overrides[get_app_settings] = lambda: app.state.settings.model_copy(
        update={"invite_ttl_days": 2}
    )
    try:
        created = await invite(client, teacher)
    finally:
        del app.dependency_overrides[get_app_settings]
    made, expires = (datetime.fromisoformat(created[key]) for key in ("createdAt", "expiresAt"))
    assert expires - made == timedelta(days=2)


async def test_a_code_is_typed_in_any_case(
    client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    code = (await invite(client, teacher))["code"]
    assert (
        await client.post(f"{API}/invites/{code.upper()}/accept", headers=auth)
    ).status_code == 200


async def test_an_invitation_that_does_not_work_says_nothing_else(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    async with new_client(app) as browser:
        other = await register(browser, "other@example.com")
    revoked = (await invite(client, teacher))["code"]
    expired = (await invite(client, teacher))["code"]
    used = (await invite(client, teacher))["code"]
    assert (
        await client.delete(f"{API}/teaching/invites/{revoked}", headers=teacher)
    ).status_code == 204
    assert (await client.post(f"{API}/invites/{used}/accept", headers=other)).status_code == 200
    database: Database = app.state.db
    async with database.session_factory() as session, session.begin():
        await session.execute(
            update(TeacherInvite)
            .where(TeacherInvite.code == expired)
            .values(expires_at=utcnow() - timedelta(minutes=1))
        )

    answers = []
    for code in (revoked, expired, used, "nosuchcode12"):
        for method, url in (
            ("GET", f"{API}/invites/{code}"),
            ("POST", f"{API}/invites/{code}/accept"),
        ):
            response = await client.request(method, url, headers=auth)
            assert response.status_code == 404, (method, code)
            answers.append(response.json())
    # Revoked, expired, used by somebody else or never made: the same answer.
    assert all(answer == answers[0] for answer in answers)
    assert answers[0]["error"]["code"] == "invite_not_found"
    assert (await client.get(f"{API}/teaching/invites", headers=teacher)).json() == []
    assert (await client.get(f"{API}/me/teachers", headers=auth)).json() == []


async def test_invitations_are_a_teachers_own(
    client: httpx.AsyncClient, teacher: Headers, colleague: Headers, auth: Headers
) -> None:
    code = (await invite(client, teacher))["code"]
    # A student has no invitations to make, and a colleague cannot revoke this one.
    for method, url in [
        ("POST", f"{API}/teaching/invites"),
        ("GET", f"{API}/teaching/invites"),
        ("GET", f"{API}/teaching/students"),
    ]:
        refused = await client.request(method, url, headers=auth)
        assert refused.status_code == 403 and refused.json()["error"]["code"] == "teacher_required"
    foreign = await client.delete(f"{API}/teaching/invites/{code}", headers=colleague)
    assert foreign.status_code == 404
    assert (await client.get(f"{API}/invites/{code}")).status_code == 401
    assert (
        await client.delete(f"{API}/teaching/invites/{code}", headers=teacher)
    ).status_code == 204


async def test_only_a_student_has_teachers(
    client: httpx.AsyncClient, teacher: Headers, colleague: Headers, root: Headers
) -> None:
    """A teacher is nobody's student, their own or a colleague's; neither is root."""
    code = (await invite(client, teacher))["code"]
    for who in (teacher, colleague, root):
        for method, url in (
            ("GET", f"{API}/invites/{code}"),
            ("POST", f"{API}/invites/{code}/accept"),
            ("GET", f"{API}/me/teachers"),
            ("DELETE", f"{API}/me/teachers/{await me(client, teacher)}"),
        ):
            refused = await client.request(method, url, headers=who)
            assert refused.status_code == 403, (method, url)
            assert refused.json()["error"]["code"] == "student_required"
    # Nobody joined, and the invitation is still there for a student.
    assert (await client.get(f"{API}/teaching/students", headers=teacher)).json() == []
    [listed] = (await client.get(f"{API}/teaching/invites", headers=teacher)).json()
    assert listed["code"] == code


async def test_only_so_many_invitations_work_at_once(
    client: httpx.AsyncClient, teacher: Headers
) -> None:
    for _ in range(20):
        await invite(client, teacher)
    refused = await client.post(f"{API}/teaching/invites", headers=teacher)
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "too_many_invites"


async def test_an_invitation_that_was_used_makes_room_for_another(
    client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    for _ in range(19):
        await invite(client, teacher)
    await join(client, teacher, auth)
    assert len((await client.get(f"{API}/teaching/invites", headers=teacher)).json()) == 19
    await invite(client, teacher)


# ------------------------------------------------------------------- sharing content


async def test_a_private_lesson_is_shared_with_chosen_students(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    async with new_client(app) as browser:
        other = await register(browser, "other@example.com")
    await join(client, teacher, auth)
    await join(client, teacher, other)
    await private_lesson(client, teacher)
    url = f"{API}/content/{MY_LESSON}"
    assert (await client.get(url, headers=auth)).status_code == 404

    shared = await share(client, teacher, MY_LESSON, await me(client, auth))
    assert shared.status_code == 200
    assert shared.json() == {"studentIds": [await me(client, auth)]}
    assert (
        await client.get(f"{API}/teaching/grants/{MY_LESSON}", headers=teacher)
    ).json() == shared.json()

    # The chosen student sees it, finds it in their own list, and can take it.
    assert (await client.get(url, headers=auth)).status_code == 200
    assert await shared_with(client, auth) == [MY_LESSON]
    started = await client.post(
        f"{API}/attempts", headers=auth, json={"kind": "lesson_test", "targetId": MY_LESSON}
    )
    assert started.status_code == 200
    # It is still private: not in the hub, and not for the teacher's other student.
    hub = (await client.get(f"{API}/catalog", headers=auth)).json()["items"]
    assert MY_LESSON not in {item["id"] for item in hub}
    assert (await client.get(url, headers=other)).status_code == 404
    assert await shared_with(client, other) == []

    # The set is replaced as a whole.
    await share(client, teacher, MY_LESSON, await me(client, other))
    assert (await client.get(url, headers=auth)).status_code == 404
    assert (await client.get(url, headers=other)).status_code == 200


async def test_a_private_course_is_shared_with_its_lessons(
    client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    await join(client, teacher, auth)
    await private_course(client, teacher)
    assert (await client.get(f"{API}/content/{MY_COURSE}", headers=auth)).status_code == 404
    await share(client, teacher, MY_COURSE, await me(client, auth))

    served = await client.get(f"{API}/content/{MY_COURSE}", headers=auth)
    assert served.status_code == 200 and served.json()["visibility"] == "private"
    assert served.json()["canEdit"] is False
    assert (await client.get(f"{API}/progress/{MY_COURSE}", headers=auth)).status_code == 200
    [item] = (await client.get(f"{API}/catalog/shared", headers=auth)).json()
    assert (item["kind"], item["id"], item["author"]["name"]) == ("course", MY_COURSE, "Anna")
    # Seeing is all a student gets.
    assert (await client.get(f"{STUDIO}/{MY_COURSE}", headers=auth)).status_code == 403


async def test_access_is_given_to_own_students_only(
    client: httpx.AsyncClient, teacher: Headers, colleague: Headers, auth: Headers
) -> None:
    await private_lesson(client, teacher)
    stranger = await me(client, auth)
    refused = await share(client, teacher, MY_LESSON, stranger)
    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "not_your_student"
    assert refused.json()["error"]["details"] == {"studentIds": [stranger]}
    # Being a student of someone else does not count.
    await join(client, colleague, auth)
    assert (await share(client, teacher, MY_LESSON, stranger)).status_code == 422
    assert (await client.get(f"{API}/content/{MY_LESSON}", headers=auth)).status_code == 404


async def test_only_the_author_shares_their_content(
    client: httpx.AsyncClient, teacher: Headers, colleague: Headers, auth: Headers, author: Headers
) -> None:
    await private_lesson(client, teacher)
    await join(client, colleague, auth)
    student = await me(client, auth)
    # Private and someone else's: it does not exist.
    for method, body in (("GET", None), ("PUT", {"studentIds": [student]})):
        foreign = await client.request(
            method, f"{API}/teaching/grants/{MY_LESSON}", headers=colleague, json=body
        )
        assert foreign.status_code == 404
    # Public and someone else's: seen, not shared.
    public = await client.get(f"{API}/teaching/grants/{COURSE}", headers=colleague)
    assert public.status_code == 403 and public.json()["error"]["code"] == "author_required"
    # A lesson of a course is shared with its course, not by itself.
    for inside in (f"{COURSE}/notes-on-the-staff", f"{OFFICIAL_HANDLE}/-/notes-on-the-staff"):
        found = await client.get(f"{API}/teaching/grants/{inside}", headers=author)
        assert found.status_code == 404, inside
    assert (
        await client.get(f"{API}/teaching/grants/teacher/-/nope", headers=teacher)
    ).status_code == 404


async def test_a_student_cannot_open_private_content_to_others(
    client: httpx.AsyncClient, teacher: Headers, auth: Headers, app: FastAPI
) -> None:
    """Sharing is the author's, and the author is a teacher: a student the course was
    shared with can read it, and can neither pass it on nor publish it."""
    await private_course(client, teacher)
    await private_lesson(client, teacher)
    await join(client, teacher, auth)
    student = await me(client, auth)
    async with new_client(app) as browser:
        friend_headers = await register(browser, "friend@example.com")
    await join(client, teacher, friend_headers)
    friend = await me(client, friend_headers)
    for address in (MY_COURSE, MY_LESSON):
        assert (await share(client, teacher, address, student)).status_code == 200

    assert (await client.get(f"{API}/content/{MY_COURSE}", headers=auth)).status_code == 200
    for address in (MY_COURSE, MY_LESSON):
        grants = f"{API}/teaching/grants/{address}"
        for method, url, body in (
            ("GET", grants, None),
            ("PUT", grants, {"studentIds": [student, friend]}),
            ("PUT", publication(address), {"visibility": "public"}),
        ):
            refused = await client.request(method, url, headers=auth, json=body)
            assert refused.status_code == 403, (method, url)
            assert refused.json()["error"]["code"] == "teacher_required"
    # Nothing changed hands: the friend, a student of the same teacher, sees neither.
    assert await shared_with(client, friend_headers) == []
    for url in (f"content/{MY_COURSE}", f"content/{MY_LESSON}"):
        assert (await client.get(f"{API}/{url}", headers=friend_headers)).status_code == 404
    hub = (await client.get(f"{API}/catalog", headers=friend_headers)).json()["items"]
    assert {MY_COURSE, MY_LESSON}.isdisjoint(item["id"] for item in hub)


async def links(app: FastAPI) -> list[tuple[uuid.UUID, uuid.UUID]]:
    database: Database = app.state.db
    async with database.session_factory() as session:
        rows = await session.execute(select(TeacherStudent.teacher_id, TeacherStudent.student_id))
        return [(row[0], row[1]) for row in rows]


async def grants(app: FastAPI) -> int:
    database: Database = app.state.db
    async with database.session_factory() as session:
        return len(list(await session.scalars(select(AccessGrant))))


def test_the_roles_are_kept_apart_by_a_hook_of_this_module() -> None:
    assert links_follow_the_role in role_hooks()


async def test_a_student_given_another_role_has_no_teachers_any_more(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, auth: Headers, settings: Settings
) -> None:
    await private_course(client, teacher)
    await join(client, teacher, auth)
    student = await me(client, auth)
    await share(client, teacher, MY_COURSE, student)
    assert (await client.get(f"{API}/content/{MY_COURSE}", headers=auth)).status_code == 200

    await set_role(settings, "anna@example.com", "teacher")
    # A teacher now: nobody's student, and what was open to the student is not theirs.
    assert await links(app) == [] and await grants(app) == 0
    assert (await client.get(f"{API}/teaching/students", headers=teacher)).json() == []
    assert (await client.get(f"{API}/content/{MY_COURSE}", headers=auth)).status_code == 404
    assert await shared_with(client, auth) == []
    # Private and somebody else's: for this teacher it does not exist.
    assert (await share(client, auth, MY_COURSE, student)).status_code == 404

    # A student again starts with no teachers: what ended does not come back by itself.
    await set_role(settings, "anna@example.com", "student")
    assert (await client.get(f"{API}/me/teachers", headers=auth)).json() == []
    assert (await client.get(f"{API}/content/{MY_COURSE}", headers=auth)).status_code == 404


async def test_a_teacher_given_another_role_has_no_students_any_more(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, auth: Headers, settings: Settings
) -> None:
    await private_course(client, teacher)
    await private_lesson(client, teacher)
    await join(client, teacher, auth)
    student = await me(client, auth)
    for address in (MY_COURSE, MY_LESSON):
        await share(client, teacher, address, student)
    assert sorted(await shared_with(client, auth)) == sorted([MY_COURSE, MY_LESSON])
    waiting = (await invite(client, teacher))["code"]

    # The author stops being a teacher: nobody is left who may open it to others.
    await set_role(settings, "teacher@example.com", "student")
    assert await links(app) == [] and await grants(app) == 0
    assert await shared_with(client, auth) == []
    assert (await client.get(f"{API}/me/teachers", headers=auth)).json() == []
    for url in (f"content/{MY_COURSE}", f"content/{MY_LESSON}"):
        assert (await client.get(f"{API}/{url}", headers=auth)).status_code == 404
    refused = await share(client, teacher, MY_COURSE, student)
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "teacher_required"
    # The invitations they made stop working with them.
    assert (await client.get(f"{API}/invites/{waiting}", headers=auth)).status_code == 404
    # It is still theirs to read.
    own = await client.get(f"{API}/content/{MY_COURSE}", headers=teacher)
    assert own.status_code == 200

    # A teacher again starts over: no students, nothing shared, no invitations.
    await set_role(settings, "teacher@example.com", "teacher")
    assert (await client.get(f"{API}/teaching/students", headers=teacher)).json() == []
    assert (await client.get(f"{API}/teaching/invites", headers=teacher)).json() == []
    assert await shared_with(client, auth) == []
    assert (await client.get(f"{API}/content/{MY_COURSE}", headers=auth)).status_code == 404
    assert (await client.get(f"{API}/teaching/grants/{MY_COURSE}", headers=teacher)).json() == {
        "studentIds": []
    }


async def test_giving_the_role_an_account_has_changes_nothing(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, auth: Headers, settings: Settings
) -> None:
    await join(client, teacher, auth)
    await set_role(settings, "teacher@example.com", "teacher")
    await set_role(settings, "anna@example.com", "student")
    assert len(await links(app)) == 1


async def test_a_role_changes_only_the_links_of_that_account(
    app: FastAPI,
    client: httpx.AsyncClient,
    teacher: Headers,
    colleague: Headers,
    auth: Headers,
    settings: Settings,
) -> None:
    student = await me(client, auth)
    await join(client, teacher, auth)
    await join(client, colleague, auth)
    await private_lesson(client, teacher, "from-teacher")
    await private_lesson(client, colleague, "from-colleague")
    await share(client, teacher, "teacher/-/from-teacher", student)
    await share(client, colleague, "colleague/-/from-colleague", student)

    await set_role(settings, "teacher@example.com", "admin")
    assert await shared_with(client, auth) == ["colleague/-/from-colleague"]
    [mine] = (await client.get(f"{API}/me/teachers", headers=auth)).json()
    assert mine["id"] == await me(client, colleague)


@pytest.mark.parametrize("who_ends", ["teacher", "student"])
async def test_ending_the_link_ends_the_access_it_gave(
    client: httpx.AsyncClient, teacher: Headers, auth: Headers, who_ends: str
) -> None:
    await join(client, teacher, auth)
    await private_lesson(client, teacher)
    await private_course(client, teacher)
    student = await me(client, auth)
    await share(client, teacher, MY_LESSON, student)
    await share(client, teacher, MY_COURSE, student)
    assert sorted(await shared_with(client, auth)) == sorted([MY_COURSE, MY_LESSON])

    if who_ends == "teacher":
        ended = await client.delete(f"{API}/teaching/students/{student}", headers=teacher)
    else:
        ended = await client.delete(f"{API}/me/teachers/{await me(client, teacher)}", headers=auth)
    assert ended.status_code == 204

    assert await shared_with(client, auth) == []
    assert (await client.get(f"{API}/content/{MY_LESSON}", headers=auth)).status_code == 404
    assert (await client.get(f"{API}/content/{MY_COURSE}", headers=auth)).status_code == 404
    assert (await client.get(f"{API}/teaching/students", headers=teacher)).json() == []
    assert (await client.get(f"{API}/me/teachers", headers=auth)).json() == []
    grants = await client.get(f"{API}/teaching/grants/{MY_LESSON}", headers=teacher)
    assert grants.json() == {"studentIds": []}
    # Ending what has ended is refused, not silently accepted.
    again = await client.delete(f"{API}/teaching/students/{student}", headers=teacher)
    assert again.status_code == 404 and again.json()["error"]["code"] == "link_not_found"


async def test_ending_one_link_leaves_what_another_teacher_shared(
    client: httpx.AsyncClient, teacher: Headers, colleague: Headers, auth: Headers
) -> None:
    student = await me(client, auth)
    await join(client, teacher, auth)
    await join(client, colleague, auth)
    await private_lesson(client, teacher, "from-teacher")
    await private_lesson(client, colleague, "from-colleague")
    await share(client, teacher, "teacher/-/from-teacher", student)
    await share(client, colleague, "colleague/-/from-colleague", student)

    await client.delete(f"{API}/teaching/students/{student}", headers=teacher)
    assert await shared_with(client, auth) == ["colleague/-/from-colleague"]


async def test_shared_content_that_is_archived_or_made_public_leaves_the_shared_list(
    client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    await join(client, teacher, auth)
    await private_lesson(client, teacher)
    await share(client, teacher, MY_LESSON, await me(client, auth))

    await client.put(publication(MY_LESSON), headers=teacher, json={"archived": True})
    assert await shared_with(client, auth) == []
    assert (await client.get(f"{API}/content/{MY_LESSON}", headers=auth)).status_code == 404
    await client.put(
        publication(MY_LESSON), headers=teacher, json={"archived": False, "visibility": "public"}
    )
    # Public now: it is in the hub for everyone, not in anyone's private list.
    assert await shared_with(client, auth) == []
    assert (await client.get(f"{API}/content/{MY_LESSON}", headers=auth)).status_code == 200


# ----------------------------------------------------------------------- the database


async def test_the_database_keeps_links_and_grants_sane(
    app: FastAPI, client: httpx.AsyncClient, teacher: Headers, auth: Headers
) -> None:
    database: Database = app.state.db
    teacher_id = uuid.UUID(await me(client, teacher))
    student_id = uuid.UUID(await me(client, auth))
    async with database.session_factory() as session:
        session.add(TeacherStudent(teacher_id=teacher_id, student_id=teacher_id))
        with pytest.raises(IntegrityError, match="not_own_student"):
            await session.commit()
    await private_lesson(client, teacher)
    for grant in (
        AccessGrant(student_id=student_id),  # for nothing
        AccessGrant(student_id=student_id, lesson_id=MY_LESSON, course_id=COURSE),
    ):
        async with database.session_factory() as session:
            session.add(grant)
            with pytest.raises(IntegrityError, match="one_resource"):
                await session.commit()
    await join(client, teacher, auth)
    await share(client, teacher, MY_LESSON, str(student_id))
    async with database.session_factory() as session:
        session.add(AccessGrant(student_id=student_id, lesson_id=MY_LESSON))
        with pytest.raises(IntegrityError, match="uq_access_grants_lesson_student"):
            await session.commit()
    async with database.session_factory() as session:
        assert len(list(await session.scalars(select(AccessGrant)))) == 1
