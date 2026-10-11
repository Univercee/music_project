from __future__ import annotations

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.auth.models import OFFICIAL_USER_ID, User
from app.core.db import Database
from app.core.mail import MemoryMailer
from tests.conftest import PASSWORD, register

pytestmark = pytest.mark.db

API = "/api/v1"
COURSE = "solfeggio-basics"
Headers = dict[str, str]


# ------------------------------------------------------------------------ health


async def test_health_and_readiness(client: httpx.AsyncClient) -> None:
    assert (await client.get(f"{API}/healthz")).json() == {"status": "ok", "content_version": None}
    ready = (await client.get(f"{API}/readyz")).json()
    assert ready["status"] == "ok" and ready["content_version"]


async def test_errors_share_one_shape(client: httpx.AsyncClient, auth: Headers) -> None:
    missing = await client.get(f"{API}/content/lessons/nope", headers=auth)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "lesson_not_found"

    invalid = await client.post(f"{API}/auth/login", json={"email": "not-an-email"})
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "validation_error"

    assert (await client.get(f"{API}/no-such-route")).json()["error"]["code"] == "not_found"
    unsigned = await client.get(f"{API}/progress/courses/{COURSE}")
    assert unsigned.json()["error"]["code"] == "not_authenticated"


# ----------------------------------------------------------------------- content


async def test_content_is_for_signed_in_accounts(client: httpx.AsyncClient) -> None:
    for path in (
        f"/content/courses/{COURSE}",
        "/content/lessons/notes-on-the-staff",
        "/catalog",
    ):
        response = await client.get(f"{API}{path}")
        assert response.status_code == 401, path
        assert response.json()["error"]["code"] == "not_authenticated"


async def test_course_tree_is_localized(client: httpx.AsyncClient, auth: Headers) -> None:
    url = f"{API}/content/courses/{COURSE}"
    english = (await client.get(url, headers=auth)).json()
    russian = (await client.get(url, params={"lang": "ru"}, headers=auth)).json()
    chinese = (await client.get(url, params={"lang": "zh-CN"}, headers=auth)).json()

    assert english["locale"] == "en" and english["locales"] == ["en", "ru", "zh"]
    assert russian["title"] == "Сольфеджио: основы"
    assert chinese["locale"] == "zh"
    topic = russian["topics"][0]
    assert topic["title"] == "Основы нотной записи"
    assert [lesson["id"] for lesson in topic["lessons"]] == [
        "notes-on-the-staff",
        "rhythm-and-intervals",
    ]
    assert topic["check"]["itemCount"] == 11
    # Who wrote it, and that the one asking is not that author.
    assert english["author"] == {
        "id": str(OFFICIAL_USER_ID),
        "name": "ProjectMusic",
        "official": True,
    }
    assert english["visibility"] == "public" and english["canEdit"] is False


async def test_the_language_defaults_to_that_of_the_account(
    client: httpx.AsyncClient, auth: Headers
) -> None:
    await client.patch(f"{API}/users/me", headers=auth, json={"locale": "ru"})
    course = (await client.get(f"{API}/content/courses/{COURSE}", headers=auth)).json()
    assert course["locale"] == "ru"


async def test_a_course_is_asked_for_by_its_id_and_nothing_else(
    client: httpx.AsyncClient, auth: Headers
) -> None:
    assert (await client.get(f"{API}/content/courses/{COURSE}", headers=auth)).status_code == 200
    assert (await client.get(f"{API}/content/courses/nope", headers=auth)).status_code == 404
    # The addresses of the release that had one course are gone with it.
    assert (await client.get(f"{API}/content/course", headers=auth)).status_code == 404
    assert (await client.get(f"{API}/progress", headers=auth)).status_code == 404


async def test_content_is_cacheable_by_the_browser_only(
    client: httpx.AsyncClient, auth: Headers
) -> None:
    url = f"{API}/content/courses/{COURSE}"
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


async def test_lesson_never_exposes_exercises(client: httpx.AsyncClient, auth: Headers) -> None:
    response = await client.get(
        f"{API}/content/lessons/rhythm-and-intervals", params={"lang": "en"}, headers=auth
    )
    lesson = response.json()
    assert (lesson["courseId"], lesson["topicId"]) == (COURSE, "notation-basics")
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
    old_cookie = client.cookies["fml_refresh"]

    refreshed = await client.post(f"{API}/auth/refresh")
    assert refreshed.status_code == 200
    headers = {"Authorization": f"Bearer {refreshed.json()['accessToken']}"}
    assert (await client.get(f"{API}/users/me", headers=headers)).status_code == 200
    assert client.cookies["fml_refresh"] != old_cookie


async def test_a_used_refresh_token_cannot_be_reused(
    client: httpx.AsyncClient, app: FastAPI
) -> None:
    await register(client)
    old_cookie = client.cookies["fml_refresh"]
    assert (await client.post(f"{API}/auth/refresh")).status_code == 200

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as thief:
        thief.cookies.set("fml_refresh", old_cookie, domain="testserver", path="/api/v1/auth")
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
