from __future__ import annotations

import httpx
import pytest
from fastapi import FastAPI

from tests.conftest import PASSWORD, register

pytestmark = pytest.mark.db

API = "/api/v1"


# ------------------------------------------------------------------------ health


async def test_health_and_readiness(client: httpx.AsyncClient) -> None:
    assert (await client.get(f"{API}/healthz")).json() == {"status": "ok", "content_version": None}
    ready = (await client.get(f"{API}/readyz")).json()
    assert ready["status"] == "ok" and ready["content_version"]


async def test_errors_share_one_shape(client: httpx.AsyncClient) -> None:
    missing = await client.get(f"{API}/content/lessons/nope")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "lesson_not_found"

    invalid = await client.post(f"{API}/auth/login", json={"email": "not-an-email"})
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "validation_error"

    assert (await client.get(f"{API}/no-such-route")).json()["error"]["code"] == "not_found"
    assert (await client.get(f"{API}/progress")).json()["error"]["code"] == "not_authenticated"


# ----------------------------------------------------------------------- content


async def test_course_tree_is_localized(client: httpx.AsyncClient) -> None:
    english = (await client.get(f"{API}/content/course")).json()
    russian = (await client.get(f"{API}/content/course", params={"lang": "ru"})).json()
    chinese = (await client.get(f"{API}/content/course", params={"lang": "zh-CN"})).json()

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


async def test_content_is_cacheable(client: httpx.AsyncClient) -> None:
    first = await client.get(f"{API}/content/course", params={"lang": "ru"})
    etag = first.headers["etag"]
    assert "public" in first.headers["cache-control"]

    unchanged = await client.get(
        f"{API}/content/course", params={"lang": "ru"}, headers={"If-None-Match": etag}
    )
    assert unchanged.status_code == 304 and unchanged.content == b""

    other_language = await client.get(
        f"{API}/content/course", params={"lang": "en"}, headers={"If-None-Match": etag}
    )
    assert other_language.status_code == 200


async def test_lesson_never_exposes_exercises(client: httpx.AsyncClient) -> None:
    response = await client.get(
        f"{API}/content/lessons/rhythm-and-intervals", params={"lang": "en"}
    )
    lesson = response.json()
    assert lesson["topicId"] == "notation-basics"
    assert lesson["test"] == {"itemCount": 11, "passScore": 0.75}
    kinds = {step["kind"] for step in lesson["steps"]}
    assert kinds == {"theory", "practice"}
    assert "solution" not in response.text and "correct" not in response.text

    notation = lesson["steps"][0]["blocks"][1]
    assert notation["type"] == "notation" and notation["audio"]["timbre"] == "click"


async def test_glossary(client: httpx.AsyncClient) -> None:
    glossary = (await client.get(f"{API}/content/glossary", params={"lang": "ru"})).json()
    assert glossary["defaultNaming"] == "solfege"
    assert glossary["notes"]["solfege"]["names"]["G"] == "соль"
    assert glossary["intervals"]["M3"] == {"name": "большая терция", "short": "б3"}
    assert "$schema" not in glossary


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


async def test_email_is_unique_regardless_of_case(client: httpx.AsyncClient) -> None:
    await register(client, "anna@example.com")
    again = await client.post(
        f"{API}/auth/register",
        json={"email": "ANNA@example.com", "password": PASSWORD, "displayName": "A"},
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "email_taken"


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
    response = await client.post(
        f"{API}/auth/register",
        json={"email": "a@example.com", "password": PASSWORD, "displayName": "A"},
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
