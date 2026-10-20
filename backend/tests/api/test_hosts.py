"""The installation on hosts of its own: one session for all of them, the developer
role, and the way into the tools at dev."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import jwt
import pytest
from fastapi import FastAPI
from pydantic import ValidationError

from app.auth.deps import get_app_settings
from app.auth.router import DEV_COOKIE, REFRESH_COOKIE
from app.core.config import Settings
from app.core.security import create_access_token, create_dev_token
from scripts.roles import set_role
from tests.conftest import LEARNER_EMAIL, ROOT_EMAIL, new_client, register

pytestmark = pytest.mark.db

API = "/api/v1"
Headers = dict[str, str]


def on_hosts(settings: Settings) -> Settings:
    return settings.model_copy(
        update={"base_domain": "example.com", "public_url": "https://example.com"}
    )


# ------------------------------------------------------------------- where things are


async def test_one_address_holds_everything_unless_a_domain_is_set(
    client: httpx.AsyncClient, settings: Settings
) -> None:
    site = (await client.get(f"{API}/site")).json()
    here = settings.public_url
    assert site == {"subdomains": False, "home": here, "app": here, "admin": here, "dev": here}
    assert settings.cookie_domain is None


async def test_with_a_domain_each_part_has_its_host(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    app.dependency_overrides[get_app_settings] = lambda: on_hosts(app.state.settings)
    try:
        site = (await client.get(f"{API}/site")).json()
    finally:
        del app.dependency_overrides[get_app_settings]
    assert site == {
        "subdomains": True,
        "home": "https://example.com",
        "app": "https://app.example.com",
        "admin": "https://admin.example.com",
        "dev": "https://dev.example.com",
    }


def test_hosts_keep_the_port_of_the_front_page() -> None:
    local = Settings(
        base_domain="easymusic.localhost", public_url="http://easymusic.localhost:8090/"
    )
    assert local.host_url("app") == "http://app.easymusic.localhost:8090"
    assert local.cookie_domain == "easymusic.localhost"


def test_the_front_page_must_be_at_the_domain() -> None:
    with pytest.raises(ValidationError, match="APP_PUBLIC_URL must be at APP_BASE_DOMAIN"):
        Settings(base_domain="example.com", public_url="https://app.example.com")


# --------------------------------------------------------------------- one session


def cookie_line(response: httpx.Response, name: str) -> str:
    [line] = [value for value in response.headers.get_list("set-cookie") if value.startswith(name)]
    return line


async def test_the_session_cookie_is_for_every_host_of_the_domain(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    await register(client)
    alone = await client.post(f"{API}/auth/refresh")
    assert "Domain=" not in cookie_line(alone, REFRESH_COOKIE)

    app.dependency_overrides[get_app_settings] = lambda: on_hosts(app.state.settings)
    try:
        shared = await client.post(f"{API}/auth/refresh")
        line = cookie_line(shared, REFRESH_COOKIE)
        # For the whole domain, and still out of reach of scripts and of other sites.
        assert "Domain=example.com" in line
        assert "HttpOnly" in line and "SameSite=strict" in line
        assert f"Path={API}/auth" in line
        # Signing out takes it back from every host: the same domain, or it would stay.
        out = await client.post(f"{API}/auth/logout")
        assert "Domain=example.com" in cookie_line(out, REFRESH_COOKIE)
    finally:
        del app.dependency_overrides[get_app_settings]


async def test_a_host_asks_its_own_api_and_another_site_is_refused(
    client: httpx.AsyncClient,
) -> None:
    """Each host proxies its own /api, so a page and the API it asks are one origin
    at every host. A page of another host of the same domain is not."""
    await register(client)
    sibling = await client.post(
        f"{API}/auth/refresh", headers={"Origin": "https://admin.testserver"}
    )
    assert sibling.status_code == 403 and sibling.json()["error"]["code"] == "bad_origin"


# ------------------------------------------------------------------- the developer


@pytest.fixture
async def developer(client: httpx.AsyncClient, settings: Settings) -> Headers:
    headers = await register(client)
    await set_role(settings, LEARNER_EMAIL, "developer")
    return headers


async def test_a_developer_is_made_on_the_server_and_has_no_part_in_the_product(
    client: httpx.AsyncClient, developer: Headers, root: Headers
) -> None:
    assert (await client.get(f"{API}/users/me", headers=developer)).json()["role"] == "developer"
    for url, code in (
        (f"{API}/authoring", "teacher_required"),
        (f"{API}/teaching/students", "teacher_required"),
        (f"{API}/me/teachers", "student_required"),
        (f"{API}/access/users", "root_required"),
    ):
        refused = await client.get(url, headers=developer)
        assert refused.status_code == 403, url
        assert refused.json()["error"]["code"] == code
    assert (await client.get(f"{API}/moderation/cases", headers=developer)).status_code == 403
    # Root sees them among the accounts, and can list them alone.
    listed = await client.get(f"{API}/access/users", headers=root, params={"role": "developer"})
    assert [item["email"] for item in listed.json()["items"]] == [LEARNER_EMAIL]


async def test_nobody_registers_as_a_developer(client: httpx.AsyncClient) -> None:
    asked = await client.post(
        f"{API}/auth/register",
        json={"email": "dev@example.com", "displayName": "Dev", "role": "developer"},
    )
    assert asked.status_code == 422


# --------------------------------------------------------------------- the tools


async def open_tools(client: httpx.AsyncClient, headers: Headers) -> httpx.Response:
    return await client.post(f"{API}/auth/dev-session", headers=headers)


async def test_a_developer_is_let_into_the_tools(
    client: httpx.AsyncClient, developer: Headers
) -> None:
    assert (await client.get(f"{API}/auth/gate")).status_code == 401

    opened = await open_tools(client, developer)
    assert opened.status_code == 204
    line = cookie_line(opened, DEV_COOKIE)
    # Of this host alone, and not for scripts.
    assert "Domain=" not in line and "HttpOnly" in line and "Path=/" in line
    assert "SameSite=strict" in line and "Max-Age=28800" in line

    let_in = await client.get(f"{API}/auth/gate")
    assert let_in.status_code == 204
    # Who it is, for a tool that signs people in by what the gateway tells it.
    assert let_in.headers["X-Auth-User"] == LEARNER_EMAIL
    assert let_in.headers["X-Auth-Role"] == "developer"


async def test_root_goes_into_the_tools_with_the_account_it_has(
    client: httpx.AsyncClient, root: Headers
) -> None:
    assert (await open_tools(client, root)).status_code == 204
    let_in = await client.get(f"{API}/auth/gate")
    assert let_in.status_code == 204 and let_in.headers["X-Auth-User"] == ROOT_EMAIL


@pytest.mark.parametrize("role", ["student", "teacher", "admin"])
async def test_nobody_else_is_let_into_the_tools(
    app: FastAPI, client: httpx.AsyncClient, settings: Settings, role: str
) -> None:
    async with new_client(app) as browser:
        headers = await register(browser, "other@example.com")
    await set_role(settings, "other@example.com", role)
    refused = await open_tools(client, headers)
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "developer_required"
    assert DEV_COOKIE not in refused.headers.get("set-cookie", "")
    assert (await client.get(f"{API}/auth/gate")).status_code == 401
    assert (await client.post(f"{API}/auth/dev-session")).status_code == 401


async def test_a_developer_no_longer_is_out_with_the_next_request(
    client: httpx.AsyncClient, developer: Headers, settings: Settings
) -> None:
    await open_tools(client, developer)
    assert (await client.get(f"{API}/auth/gate")).status_code == 204
    # The cookie is still good for hours; the account behind it is read every time.
    await set_role(settings, LEARNER_EMAIL, "student")
    assert (await client.get(f"{API}/auth/gate")).status_code == 401
    await set_role(settings, LEARNER_EMAIL, "developer")
    assert (await client.get(f"{API}/auth/gate")).status_code == 204


async def test_signing_out_closes_the_tools(client: httpx.AsyncClient, developer: Headers) -> None:
    await open_tools(client, developer)
    out = await client.post(f"{API}/auth/logout")
    assert 'easymusic_dev=""' in cookie_line(out, DEV_COOKIE)
    assert (await client.get(f"{API}/auth/gate")).status_code == 401


async def test_a_token_opens_only_what_it_was_made_for(
    client: httpx.AsyncClient, developer: Headers, settings: Settings
) -> None:
    me = (await client.get(f"{API}/users/me", headers=developer)).json()["id"]
    # The cookie of the tools is not an access token: it lasts hours, not minutes.
    tools = create_dev_token(me, settings)
    as_bearer = await client.get(f"{API}/users/me", headers={"Authorization": f"Bearer {tools}"})
    assert as_bearer.status_code == 401
    # And an access token in the cookie's place does not open the tools.
    client.cookies.set(DEV_COOKIE, create_access_token(me, settings))
    assert (await client.get(f"{API}/auth/gate")).status_code == 401

    expired = jwt.encode(
        {"sub": me, "use": "dev", "exp": datetime.now(UTC) - timedelta(minutes=1)},
        settings.secret_key,
        algorithm="HS256",
    )
    client.cookies.set(DEV_COOKIE, expired)
    assert (await client.get(f"{API}/auth/gate")).status_code == 401
