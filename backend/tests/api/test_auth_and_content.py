from __future__ import annotations

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.auth.models import OFFICIAL_USER_ID, User
from app.core.db import Database
from app.core.mail import MemoryMailer
from tests.conftest import COURSE, OFFICIAL_HANDLE, PASSWORD, register

pytestmark = pytest.mark.db

API = "/api/v1"
Headers = dict[str, str]


# ------------------------------------------------------------------------ health


async def test_health_and_readiness(client: httpx.AsyncClient) -> None:
    assert (await client.get(f"{API}/healthz")).json() == {"status": "ok", "content_version": None}
    ready = (await client.get(f"{API}/readyz")).json()
    assert ready["status"] == "ok" and ready["content_version"]


async def test_errors_share_one_shape(client: httpx.AsyncClient, auth: Headers) -> None:
    missing = await client.get(f"{API}/content/{COURSE}/nope", headers=auth)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "lesson_not_found"

    invalid = await client.post(f"{API}/auth/login", json={"email": "not-an-email"})
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "validation_error"

    assert (await client.get(f"{API}/no-such-route")).json()["error"]["code"] == "not_found"
    unsigned = await client.get(f"{API}/attempts")
    assert unsigned.json()["error"]["code"] == "not_authenticated"


# ----------------------------------------------------------------------- content


async def test_public_content_is_read_without_an_account(client: httpx.AsyncClient) -> None:
    for path in (
        f"/content/{COURSE}",
        f"/content/{COURSE}/notes-on-the-staff",
        f"/progress/{COURSE}",
        "/catalog",
    ):
        response = await client.get(f"{API}{path}")
        assert response.status_code == 200, path
    # A session that does not work is refused even here: the client renews it first.
    broken = await client.get(f"{API}/content/{COURSE}", headers={"Authorization": "Bearer x"})
    assert broken.status_code == 401
    # Whatever is done there needs a session: a guest's, at least (test_guests.py).
    for method, path in (("POST", "/attempts"), ("PUT", f"/progress/{COURSE}/x/position")):
        response = await client.request(method, f"{API}{path}", json={})
        assert response.status_code == 401, path


async def test_course_tree_is_localized(client: httpx.AsyncClient, auth: Headers) -> None:
    url = f"{API}/content/{COURSE}"
    english = (await client.get(url, headers=auth)).json()
    russian = (await client.get(url, params={"lang": "ru"}, headers=auth)).json()
    chinese = (await client.get(url, params={"lang": "zh-CN"}, headers=auth)).json()

    assert english["locale"] == "en" and english["locales"] == ["en", "ru", "zh"]
    assert russian["title"] == "Сольфеджио: основы"
    assert chinese["locale"] == "zh"
    topic = russian["topics"][0]
    assert topic["title"] == "Основы нотной записи"
    # Everything is named by its address, which is also the path of its page.
    assert (english["id"], topic["id"]) == (COURSE, f"{COURSE}/notation-basics")
    assert [lesson["id"] for lesson in topic["lessons"]] == [
        f"{COURSE}/notes-on-the-staff",
        f"{COURSE}/rhythm-and-intervals",
    ]
    assert topic["check"]["itemCount"] == 11
    # Who wrote it, and that the one asking is not that author.
    assert english["author"] == {
        "id": str(OFFICIAL_USER_ID),
        "name": "EasyMusic",
        "handle": OFFICIAL_HANDLE,
        "official": True,
    }
    assert english["visibility"] == "public" and english["canEdit"] is False


async def test_the_language_defaults_to_that_of_the_account(
    client: httpx.AsyncClient, auth: Headers
) -> None:
    await client.patch(f"{API}/users/me", headers=auth, json={"locale": "ru"})
    course = (await client.get(f"{API}/content/{COURSE}", headers=auth)).json()
    assert course["locale"] == "ru"


async def test_content_is_asked_for_by_author_course_and_lesson(
    client: httpx.AsyncClient, auth: Headers
) -> None:
    assert f"{OFFICIAL_HANDLE}/solfeggio-basics" == COURSE
    assert (await client.get(f"{API}/content/{COURSE}", headers=auth)).status_code == 200
    lesson = await client.get(f"{API}/content/{COURSE}/notes-on-the-staff", headers=auth)
    assert lesson.status_code == 200 and lesson.json()["id"] == f"{COURSE}/notes-on-the-staff"

    # The same name under another author, or in another course, is another thing.
    for path, code in (
        (f"{OFFICIAL_HANDLE}/nope", "course_not_found"),
        ("nobody/solfeggio-basics", "course_not_found"),
        ("nobody/solfeggio-basics/notes-on-the-staff", "lesson_not_found"),
        (f"{OFFICIAL_HANDLE}/nope/notes-on-the-staff", "lesson_not_found"),
        # A lesson of a course is not also a lesson standing alone.
        (f"{OFFICIAL_HANDLE}/-/notes-on-the-staff", "lesson_not_found"),
        # A topic is not something to read.
        (f"{COURSE}/notation-basics", "lesson_not_found"),
    ):
        missing = await client.get(f"{API}/content/{path}", headers=auth)
        assert missing.status_code == 404, path
        assert missing.json()["error"]["code"] == code, path
    # A part of an address is a slug; "-" can only stand where a course would.
    for path in ("Not_A_Slug/solfeggio-basics", "-/solfeggio-basics", f"{OFFICIAL_HANDLE}/-"):
        assert (await client.get(f"{API}/content/{path}", headers=auth)).status_code == 422, path

    # The addresses of earlier releases are gone.
    for old in (
        "content/courses/solfeggio-basics",
        "content/lessons/notes-on-the-staff",
        "progress/courses/solfeggio-basics",
        "progress/lessons/notes-on-the-staff",
    ):
        assert (await client.get(f"{API}/{old}", headers=auth)).status_code == 404, old
    # The addresses of the release that had one course are gone with it.
    assert (await client.get(f"{API}/content/course", headers=auth)).status_code == 404
    assert (await client.get(f"{API}/progress", headers=auth)).status_code == 404


async def test_content_is_cacheable_by_the_browser_only(
    client: httpx.AsyncClient, auth: Headers
) -> None:
    url = f"{API}/content/{COURSE}"
    first = await client.get(url, params={"lang": "ru"}, headers=auth)
    etag = first.headers["etag"]
    # It may be private content: a shared cache must not keep it.
    assert first.headers["cache-control"] == "private, no-cache"

    unchanged = await client.get(
        url, params={"lang": "ru"}, headers={**auth, "If-None-Match": etag}
    )
    assert unchanged.status_code == 304 and unchanged.content == b""

    other_language = await client.get(
        url, params={"lang": "en"}, headers={**auth, "If-None-Match": etag}
    )
    assert other_language.status_code == 200


async def test_a_cached_course_does_not_outlive_what_it_shows(
    client: httpx.AsyncClient, auth: Headers, author: Headers
) -> None:
    """The hub named the author as the installation does now, while a course opened
    earlier went on naming them as before: the browser was told nothing had changed."""
    url = f"{API}/content/{COURSE}"
    first = await client.get(url, headers=auth)
    assert first.json()["author"]["name"] == "EasyMusic"
    etag = {"If-None-Match": first.headers["etag"]}
    assert (await client.get(url, headers={**auth, **etag})).status_code == 304

    renamed = await client.patch(
        f"{API}/users/me", headers=author, json={"displayName": "Solfeggio School"}
    )
    assert renamed.status_code == 200
    again = await client.get(url, headers={**auth, **etag})
    assert again.status_code == 200
    assert again.json()["author"]["name"] == "Solfeggio School"
    hub = (await client.get(f"{API}/catalog", headers=auth)).json()["items"]
    assert hub[0]["author"]["name"] == again.json()["author"]["name"]

    # The same for the author, who is shown whether the course is public.
    mine = await client.get(url, headers=author)
    assert mine.json()["visibility"] == "public"
    hidden = await client.put(
        f"{API}/authoring/{COURSE}/publication",
        headers=author,
        json={"visibility": "private"},
    )
    assert hidden.status_code == 200
    after = await client.get(url, headers={**author, "If-None-Match": mine.headers["etag"]})
    assert after.status_code == 200 and after.json()["visibility"] == "private"


async def test_lesson_never_exposes_exercises(client: httpx.AsyncClient, auth: Headers) -> None:
    response = await client.get(
        f"{API}/content/{COURSE}/rhythm-and-intervals", params={"lang": "en"}, headers=auth
    )
    lesson = response.json()
    assert (lesson["courseId"], lesson["topicId"]) == (COURSE, f"{COURSE}/notation-basics")
    assert lesson["test"] == {"itemCount": 11, "passScore": 0.75}
    kinds = {step["kind"] for step in lesson["steps"]}
    assert kinds == {"theory", "practice"}
    assert "solution" not in response.text and "correct" not in response.text

    notation = lesson["steps"][0]["blocks"][1]
    assert notation["type"] == "notation" and notation["audio"]["timbre"] == "click"


async def test_glossary_is_open_to_everyone(client: httpx.AsyncClient) -> None:
    response = await client.get(f"{API}/content/glossary", params={"lang": "ru"})
    glossary = response.json()
    assert "public" in response.headers["cache-control"]
    assert glossary["defaultNaming"] == "solfege"
    assert glossary["notes"]["solfege"]["names"]["G"] == "соль"
    third = glossary["intervals"]["M3"]
    assert (third["name"], third["short"]) == ("большая терция", "б3")
    assert "$schema" not in glossary
    # A language without a glossary falls back to English.
    fallback = (await client.get(f"{API}/content/glossary", params={"lang": "fr"})).json()
    assert fallback["defaultNaming"] == "letters"

    unchanged = await client.get(
        f"{API}/content/glossary",
        params={"lang": "ru"},
        headers={"If-None-Match": response.headers["etag"]},
    )
    assert unchanged.status_code == 304


# -------------------------------------------------------------------------- auth


async def test_register_then_read_and_update_profile(client: httpx.AsyncClient) -> None:
    headers = await register(client, "Anna@Example.com")
    me = (await client.get(f"{API}/users/me", headers=headers)).json()
    assert me["email"] == "anna@example.com" and me["displayName"] == "Anna"

    patched = await client.patch(
        f"{API}/users/me",
        headers=headers,
        json={"locale": "zh", "settings": {"noteNaming": "solfege"}},
    )
    assert patched.json()["locale"] == "zh"
    assert patched.json()["settings"] == {"noteNaming": "solfege"}


async def test_email_is_unique_regardless_of_case(
    client: httpx.AsyncClient, app: FastAPI, mailer: MemoryMailer
) -> None:
    await register(client, "anna@example.com")
    sent = len(mailer.outbox)
    again = await client.post(
        f"{API}/auth/register", json={"email": "ANNA@example.com", "displayName": "A"}
    )
    # The same answer as for a new address, and no second account behind it.
    assert again.status_code == 201
    assert len(mailer.outbox) == sent
    database: Database = app.state.db
    async with database.session_factory() as session:
        accounts = await session.scalars(select(User).where(User.email.ilike("anna@example.com")))
        assert [account.display_name for account in accounts] == ["Anna"]


async def test_login_rejects_bad_credentials_uniformly(client: httpx.AsyncClient) -> None:
    await register(client)
    wrong_password = await client.post(
        f"{API}/auth/login", json={"email": "anna@example.com", "password": "wrong-password"}
    )
    unknown_user = await client.post(
        f"{API}/auth/login", json={"email": "nobody@example.com", "password": PASSWORD}
    )
    assert wrong_password.status_code == unknown_user.status_code == 401
    assert wrong_password.json() == unknown_user.json()


async def test_refresh_cookie_is_httponly_and_scoped(client: httpx.AsyncClient) -> None:
    await register(client, "a@example.com")
    response = await client.post(
        f"{API}/auth/login", json={"email": "a@example.com", "password": PASSWORD}
    )
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api/v1/auth" in cookie


async def test_refresh_rotates_the_token(client: httpx.AsyncClient) -> None:
    await register(client)
    old_cookie = client.cookies["easymusic_refresh"]

    refreshed = await client.post(f"{API}/auth/refresh")
    assert refreshed.status_code == 200
    headers = {"Authorization": f"Bearer {refreshed.json()['accessToken']}"}
    assert (await client.get(f"{API}/users/me", headers=headers)).status_code == 200
    assert client.cookies["easymusic_refresh"] != old_cookie


async def test_a_used_refresh_token_cannot_be_reused(
    client: httpx.AsyncClient, app: FastAPI
) -> None:
    await register(client)
    old_cookie = client.cookies["easymusic_refresh"]
    assert (await client.post(f"{API}/auth/refresh")).status_code == 200

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as thief:
        thief.cookies.set("easymusic_refresh", old_cookie, domain="testserver", path="/api/v1/auth")
        replay = await thief.post(f"{API}/auth/refresh")
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "invalid_refresh_token"


async def test_logout_ends_the_session(client: httpx.AsyncClient) -> None:
    await register(client)
    assert (await client.post(f"{API}/auth/logout")).status_code == 204
    assert (await client.post(f"{API}/auth/refresh")).status_code == 401


async def test_cookie_endpoints_reject_other_origins(client: httpx.AsyncClient) -> None:
    await register(client)
    forged = await client.post(f"{API}/auth/refresh", headers={"Origin": "https://evil.example"})
    assert forged.status_code == 403
    assert forged.json()["error"]["code"] == "bad_origin"

    same_origin = await client.post(f"{API}/auth/refresh", headers={"Origin": "http://testserver"})
    assert same_origin.status_code == 200


async def test_access_token_is_required_and_verified(client: httpx.AsyncClient) -> None:
    assert (await client.get(f"{API}/users/me")).status_code == 401
    forged = await client.get(f"{API}/users/me", headers={"Authorization": "Bearer not.a.jwt"})
    assert forged.status_code == 401
    assert forged.json()["error"]["code"] == "invalid_token"
