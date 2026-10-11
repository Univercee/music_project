"""Accounts: registration with confirmation by e-mail, roles, the root and what it manages."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError

from app.auth.bootstrap import BootstrapError, ensure_accounts
from app.auth.models import OFFICIAL_USER_ID, EmailVerification, RefreshToken, User, UserRole
from app.auth.service import AuthService
from app.core.config import Settings
from app.core.db import Database, utcnow
from app.core.errors import NotFoundError, UnauthorizedError
from app.core.mail import MemoryMailer
from scripts.roles import change_role
from scripts.root import control_root
from tests.conftest import (
    LEARNER_EMAIL,
    OFFICIAL_EMAIL,
    PASSWORD,
    ROOT_EMAIL,
    ROOT_PASSWORD,
    confirm,
    new_client,
    register,
    sign_in,
    token_mailed_to,
)

pytestmark = pytest.mark.db

API = "/api/v1"
Headers = dict[str, str]


async def sign_up(client: httpx.AsyncClient, email: str, **extra: Any) -> httpx.Response:
    return await client.post(
        f"{API}/auth/register",
        json={"email": email, "password": PASSWORD, "displayName": "Anna", **extra},
    )


async def me(client: httpx.AsyncClient, headers: Headers) -> dict[str, Any]:
    body: dict[str, Any] = (await client.get(f"{API}/users/me", headers=headers)).json()
    return body


async def account(client: httpx.AsyncClient, root: Headers, email: str) -> dict[str, Any]:
    page = (await client.get(f"{API}/access/users", headers=root, params={"q": email})).json()
    found: dict[str, Any] = next(item for item in page["items"] if item["email"] == email)
    return found


# ------------------------------------------------------- registration and confirmation


async def test_a_new_account_must_confirm_its_email_before_signing_in(
    client: httpx.AsyncClient, app: FastAPI, mailer: MemoryMailer
) -> None:
    created = await sign_up(client, "Anna@Example.com")
    assert created.status_code == 201
    assert created.json() == {"email": "anna@example.com", "verificationRequired": True}
    # Registering gives no session: neither a token nor a cookie.
    assert "set-cookie" not in created.headers

    credentials = {"email": "anna@example.com", "password": PASSWORD}
    refused = await client.post(f"{API}/auth/login", json=credentials)
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "email_not_verified"

    mail = mailer.last_to("anna@example.com")
    assert "http://testserver/verify-email?token=" in mail.text
    await confirm(client, app, "anna@example.com")
    assert (await client.post(f"{API}/auth/login", json=credentials)).status_code == 200


async def test_the_state_of_an_account_is_told_only_to_who_knows_its_password(
    client: httpx.AsyncClient,
) -> None:
    await sign_up(client, LEARNER_EMAIL)
    guess = await client.post(
        f"{API}/auth/login", json={"email": LEARNER_EMAIL, "password": "not the password"}
    )
    assert guess.status_code == 401
    assert guess.json()["error"]["code"] == "invalid_credentials"


async def test_the_confirmation_mail_speaks_the_language_of_the_account(
    client: httpx.AsyncClient, mailer: MemoryMailer
) -> None:
    await sign_up(client, "ivan@example.com", locale="ru")
    assert mailer.last_to("ivan@example.com").subject == "Подтвердите e-mail для FiftyMinutesLearn"


async def test_a_confirmation_link_works_once(client: httpx.AsyncClient, app: FastAPI) -> None:
    await sign_up(client, LEARNER_EMAIL)
    token = token_mailed_to(app, LEARNER_EMAIL)
    assert (await client.post(f"{API}/auth/verify-email", json={"token": token})).status_code == 204
    again = await client.post(f"{API}/auth/verify-email", json={"token": token})
    assert again.status_code == 400
    assert again.json()["error"]["code"] == "invalid_verification_token"


async def test_a_confirmation_link_expires(client: httpx.AsyncClient, app: FastAPI) -> None:
    await sign_up(client, LEARNER_EMAIL)
    database: Database = app.state.db
    async with database.session_factory() as session:
        await session.execute(
            update(EmailVerification).values(expires_at=utcnow() - timedelta(minutes=1))
        )
        await session.commit()
    expired = await client.post(
        f"{API}/auth/verify-email", json={"token": token_mailed_to(app, LEARNER_EMAIL)}
    )
    assert expired.json()["error"]["code"] == "invalid_verification_token"


async def test_the_link_can_be_sent_again_and_the_old_one_stops_working(
    client: httpx.AsyncClient, app: FastAPI, mailer: MemoryMailer
) -> None:
    await sign_up(client, LEARNER_EMAIL)
    first = token_mailed_to(app, LEARNER_EMAIL)
    resent = await client.post(f"{API}/auth/resend-verification", json={"email": LEARNER_EMAIL})
    assert resent.status_code == 204
    second = token_mailed_to(app, LEARNER_EMAIL)
    assert second != first

    assert (
        await client.post(f"{API}/auth/verify-email", json={"token": second})
    ).status_code == 204
    stale = await client.post(f"{API}/auth/verify-email", json={"token": first})
    assert stale.status_code == 400

    # Nothing more is sent to a confirmed account, and nothing is revealed about
    # addresses that are not registered: the answer is always the same.
    sent = len(mailer.outbox)
    for email in (LEARNER_EMAIL, "nobody@example.com"):
        response = await client.post(f"{API}/auth/resend-verification", json={"email": email})
        assert response.status_code == 204
    assert len(mailer.outbox) == sent


async def test_confirmation_mails_are_not_sent_in_a_burst(
    client: httpx.AsyncClient, app: FastAPI, mailer: MemoryMailer, settings: Settings
) -> None:
    await sign_up(client, LEARNER_EMAIL)
    sent = len(mailer.outbox)
    patient = settings.model_copy(update={"email_resend_seconds": 60})
    app.state.settings = patient
    try:
        await client.post(f"{API}/auth/resend-verification", json={"email": LEARNER_EMAIL})
    finally:
        app.state.settings = settings
    assert len(mailer.outbox) == sent


# ------------------------------------------------------------------------------ roles


async def test_the_role_is_chosen_at_registration(client: httpx.AsyncClient, app: FastAPI) -> None:
    student = await me(client, await register(client, "student@example.com"))
    assert student["roles"] == ["student"] and student["permissions"] == []
    assert "role" not in student  # the single role of the previous release is gone

    async with new_client(app) as browser:
        teacher = await me(browser, await register(browser, "teacher@example.com", role="teacher"))
    # A teacher can do everything a student can.
    assert teacher["roles"] == ["student", "teacher"]


@pytest.mark.parametrize("role", ["admin", "root"])
async def test_only_student_and_teacher_can_be_chosen(client: httpx.AsyncClient, role: str) -> None:
    assert (await sign_up(client, "eve@example.com", role=role)).status_code == 422


async def test_a_role_cannot_be_claimed_through_the_profile(
    client: httpx.AsyncClient, auth: Headers
) -> None:
    for claim in ({"role": "admin"}, {"roles": ["admin"]}, {"permissions": ["help.edit"]}):
        assert (await client.patch(f"{API}/users/me", headers=auth, json=claim)).status_code == 422
    assert (await me(client, auth))["roles"] == ["student"]


async def test_a_student_can_become_a_teacher_later(
    client: httpx.AsyncClient, auth: Headers
) -> None:
    upgraded = await client.post(f"{API}/users/me/teacher", headers=auth)
    assert upgraded.json()["roles"] == ["student", "teacher"]
    # Doing it twice changes nothing.
    again = await client.post(f"{API}/users/me/teacher", headers=auth)
    assert again.json()["roles"] == ["student", "teacher"]


# ------------------------------------------------------------------------- the root


async def test_the_root_is_created_at_first_start(client: httpx.AsyncClient, root: Headers) -> None:
    account = await me(client, root)
    assert account["email"] == ROOT_EMAIL
    # Root and admin, but not a teacher: it runs the installation, it does not author.
    assert account["roles"] == ["admin", "root"]
    assert account["permissions"] == [
        "moderation.users.decide",
        "moderation.content.decide",
        "help.edit",
    ]


async def test_the_root_cannot_sign_in_before_confirming(client: httpx.AsyncClient) -> None:
    response = await client.post(
        f"{API}/auth/login", json={"email": ROOT_EMAIL, "password": ROOT_PASSWORD}
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "email_not_verified"


async def test_starting_again_neither_recreates_the_root_nor_writes_to_it(
    client: httpx.AsyncClient, app: FastAPI, root: Headers, settings: Settings, mailer: MemoryMailer
) -> None:
    database: Database = app.state.db
    sent = len(mailer.outbox)
    changed = settings.model_copy(
        update={"root_email": "someone-else@example.com", "root_password": "another password"}
    )
    await ensure_accounts(database.session_factory, changed, mailer)
    await ensure_accounts(database.session_factory, settings, mailer)

    assert len(mailer.outbox) == sent  # no second confirmation mail
    assert (await me(client, root))["email"] == ROOT_EMAIL  # still signed in, unchanged
    async with database.session_factory() as session:
        roots = list(await session.scalars(select(UserRole).where(UserRole.role == "root")))
        assert len(roots) == 1
        assert await session.scalar(select(User).where(User.email == changed.root_email)) is None


async def test_the_database_refuses_a_second_root(
    client: httpx.AsyncClient, app: FastAPI, auth: Headers
) -> None:
    database: Database = app.state.db
    async with database.session_factory() as session:
        learner = await session.scalar(select(User).where(User.email == LEARNER_EMAIL))
        assert learner is not None
        session.add(UserRole(user_id=learner.id, role="root"))
        with pytest.raises(IntegrityError, match="uq_user_roles_single_root"):
            await session.commit()


async def test_an_installation_without_a_root_does_not_start_unconfigured(
    client: httpx.AsyncClient, app: FastAPI, settings: Settings, mailer: MemoryMailer
) -> None:
    database: Database = app.state.db
    async with database.engine.begin() as connection:
        # Courses keep their author from being deleted, so they go first.
        await connection.execute(text("DELETE FROM courses"))
        await connection.execute(text("DELETE FROM users"))
    unconfigured = settings.model_copy(update={"root_email": "", "root_password": ""})
    with pytest.raises(BootstrapError, match="FML_ROOT_EMAIL"):
        await ensure_accounts(database.session_factory, unconfigured, mailer)


async def test_an_existing_account_with_the_root_address_becomes_the_root(
    client: httpx.AsyncClient, app: FastAPI, settings: Settings, mailer: MemoryMailer
) -> None:
    database: Database = app.state.db
    async with database.engine.begin() as connection:
        # Courses keep their author from being deleted, so they go first.
        await connection.execute(text("DELETE FROM courses"))
        await connection.execute(text("DELETE FROM users"))
    await register(client, ROOT_EMAIL, role="teacher")  # signed in, with a session cookie
    await ensure_accounts(database.session_factory, settings, mailer)

    # The earlier session is gone and the address has to be confirmed again.
    assert (await client.post(f"{API}/auth/refresh")).status_code == 401
    async with new_client(app) as browser:
        await confirm(browser, app, ROOT_EMAIL)
        promoted = await me(browser, await sign_in(browser, ROOT_EMAIL, ROOT_PASSWORD))
    assert promoted["roles"] == ["student", "teacher", "admin", "root"]


async def test_the_official_account_is_a_teacher_with_its_own_credentials(
    client: httpx.AsyncClient, author: Headers
) -> None:
    account = await me(client, author)
    assert (account["id"], account["email"]) == (str(OFFICIAL_USER_ID), OFFICIAL_EMAIL)
    assert account["roles"] == ["student", "teacher"]


async def test_without_credentials_the_official_account_cannot_be_used(
    client: httpx.AsyncClient, app: FastAPI, settings: Settings, mailer: MemoryMailer
) -> None:
    database: Database = app.state.db
    async with database.engine.begin() as connection:
        # Courses keep their author from being deleted, so they go first.
        await connection.execute(text("DELETE FROM courses"))
        await connection.execute(text("DELETE FROM users"))
    bare = settings.model_copy(update={"official_email": "", "official_password": ""})
    await ensure_accounts(database.session_factory, bare, mailer)

    # The owner of the official course exists, but nobody can sign in as it: its
    # address is not one the API accepts, and its password hash matches nothing.
    async with database.session_factory() as session:
        placeholder = await session.get(User, OFFICIAL_USER_ID)
        assert placeholder is not None and placeholder.password_hash == "!"
        service = AuthService(session, settings, mailer)
        for password in ("!", "", PASSWORD):
            with pytest.raises(UnauthorizedError):
                await service.authenticate(placeholder.email, password)
        await service.resend_verification(placeholder.email)
    for path in ("login", "resend-verification"):
        response = await client.post(
            f"{API}/auth/{path}", json={"email": placeholder.email, "password": PASSWORD}
        )
        assert response.status_code == 422
    with pytest.raises(LookupError):
        mailer.last_to(placeholder.email)

    # Credentials supplied later are taken up at the next start.
    await ensure_accounts(database.session_factory, settings, mailer)
    await confirm(client, app, OFFICIAL_EMAIL)
    assert (await me(client, await sign_in(client, OFFICIAL_EMAIL, "official password for tests")))[
        "id"
    ] == str(OFFICIAL_USER_ID)


# ------------------------------------------------------ what root manages, and only root


async def test_only_root_manages_roles_and_permissions(
    client: httpx.AsyncClient, app: FastAPI, root: Headers, auth: Headers, settings: Settings
) -> None:
    learner = await account(client, root, LEARNER_EMAIL)
    roles_url = f"{API}/access/users/{learner['id']}/roles"
    permissions_url = f"{API}/access/users/{learner['id']}/permissions"

    # Make the learner an ordinary admin: still not allowed to manage anyone.
    promoted = await client.put(roles_url, headers=root, json={"roles": ["student", "admin"]})
    assert promoted.json()["roles"] == ["student", "admin"]
    assert promoted.json()["permissions"] == []
    for method, url, body in [
        ("GET", f"{API}/access/users", None),
        ("PUT", roles_url, {"roles": ["student", "teacher", "admin"]}),
        ("PUT", permissions_url, {"permissions": ["help.edit"]}),
    ]:
        refused = await client.request(method, url, headers=auth, json=body)
        assert refused.status_code == 403, (method, url)
        assert refused.json()["error"]["code"] == "root_required"
        assert (await client.request(method, url, json=body)).status_code == 401

    # No new sign-in is needed for a change to take effect: the account is read per request.
    assert (await me(client, auth))["roles"] == ["student", "admin"]


async def test_root_decides_what_each_admin_may_do(
    client: httpx.AsyncClient, root: Headers, auth: Headers
) -> None:
    learner = await account(client, root, LEARNER_EMAIL)
    permissions_url = f"{API}/access/users/{learner['id']}/permissions"
    roles_url = f"{API}/access/users/{learner['id']}/roles"

    # Permissions are attributes of admins: a student cannot hold any.
    early = await client.put(
        permissions_url, headers=root, json={"permissions": ["moderation.users.decide"]}
    )
    assert early.status_code == 409 and early.json()["error"]["code"] == "not_an_admin"

    await client.put(roles_url, headers=root, json={"roles": ["student", "admin"]})
    granted = await client.put(
        permissions_url, headers=root, json={"permissions": ["moderation.users.decide"]}
    )
    assert granted.json()["permissions"] == ["moderation.users.decide"]
    assert (await me(client, auth))["permissions"] == ["moderation.users.decide"]

    unknown = await client.put(permissions_url, headers=root, json={"permissions": ["all"]})
    assert unknown.status_code == 422

    # Taking the admin role away takes the permissions with it, for good.
    await client.put(roles_url, headers=root, json={"roles": ["student"]})
    assert (await me(client, auth))["permissions"] == []
    restored = await client.put(roles_url, headers=root, json={"roles": ["student", "admin"]})
    assert restored.json()["permissions"] == []


async def test_the_root_role_can_be_neither_given_nor_taken(
    client: httpx.AsyncClient, root: Headers, auth: Headers
) -> None:
    learner = await account(client, root, LEARNER_EMAIL)
    given = await client.put(
        f"{API}/access/users/{learner['id']}/roles", headers=root, json={"roles": ["root"]}
    )
    assert given.status_code == 422

    itself = await account(client, root, ROOT_EMAIL)
    for path, body in [
        ("roles", {"roles": ["student"]}),
        ("permissions", {"permissions": []}),
    ]:
        taken = await client.put(
            f"{API}/access/users/{itself['id']}/{path}", headers=root, json=body
        )
        assert taken.status_code == 403
        assert taken.json()["error"]["code"] == "root_immutable"
    assert (await me(client, root))["roles"] == ["admin", "root"]


async def test_accounts_can_be_searched_filtered_and_paged(
    client: httpx.AsyncClient, app: FastAPI, root: Headers
) -> None:
    for name in ("carl", "bea", "abe"):
        async with new_client(app) as browser:
            await register(
                browser, f"{name}@example.com", role="teacher" if name == "bea" else "student"
            )

    everyone = (await client.get(f"{API}/access/users", headers=root)).json()
    emails = [item["email"] for item in everyone["items"]]
    assert emails == sorted(emails) and {ROOT_EMAIL, OFFICIAL_EMAIL} <= set(emails)

    first = (await client.get(f"{API}/access/users", headers=root, params={"limit": 2})).json()
    assert [item["email"] for item in first["items"]] == emails[:2]
    second = (
        await client.get(
            f"{API}/access/users", headers=root, params={"limit": 2, "cursor": first["nextCursor"]}
        )
    ).json()
    assert [item["email"] for item in second["items"]] == emails[2:4]

    teachers = (
        await client.get(f"{API}/access/users", headers=root, params={"role": "teacher"})
    ).json()
    assert {item["email"] for item in teachers["items"]} == {"bea@example.com", OFFICIAL_EMAIL}
    found = (await client.get(f"{API}/access/users", headers=root, params={"q": "CARL"})).json()
    assert [item["email"] for item in found["items"]] == ["carl@example.com"]


# ------------------------------------------------------------- from the server's console


async def test_roles_can_be_changed_from_the_server(
    client: httpx.AsyncClient, auth: Headers, settings: Settings
) -> None:
    line = await change_role(settings, "grant", LEARNER_EMAIL.upper(), "admin")
    assert line == f"{LEARNER_EMAIL} now has: student, admin"
    assert (await me(client, auth))["roles"] == ["student", "admin"]

    await change_role(settings, "revoke", LEARNER_EMAIL, "admin")
    assert (await me(client, auth))["roles"] == ["student"]

    with pytest.raises(NotFoundError):
        await change_role(settings, "grant", "nobody@example.com", "admin")
    with pytest.raises(ValueError, match="cannot be given"):
        await change_role(settings, "grant", LEARNER_EMAIL, "root")
    with pytest.raises(ValueError, match="at least one role"):
        await change_role(settings, "revoke", LEARNER_EMAIL, "student")


async def test_root_disable_ends_every_session_at_once(
    client: httpx.AsyncClient, app: FastAPI, settings: Settings, mailer: MemoryMailer
) -> None:
    await confirm(client, app, ROOT_EMAIL)
    root = await sign_in(client, ROOT_EMAIL, ROOT_PASSWORD)  # this browser holds the cookie
    database: Database = app.state.db

    assert "switched off" in await control_root(settings, "disable", mailer)
    # The access token issued before is refused on the very next request...
    refused = await client.get(f"{API}/users/me", headers=root)
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "account_disabled"
    # ...no session of the account is left, and it cannot open a new one.
    async with database.session_factory() as session:
        assert list(await session.scalars(select(RefreshToken))) == []
    assert (await client.post(f"{API}/auth/refresh")).status_code == 401
    again = await client.post(
        f"{API}/auth/login", json={"email": ROOT_EMAIL, "password": ROOT_PASSWORD}
    )
    assert again.status_code == 403 and again.json()["error"]["code"] == "account_disabled"

    assert "switched on" in await control_root(settings, "enable", mailer)
    assert (await me(client, await sign_in(client, ROOT_EMAIL, ROOT_PASSWORD)))[
        "email"
    ] == ROOT_EMAIL


async def test_root_confirm_closes_the_account_until_the_new_link_is_opened(
    client: httpx.AsyncClient, app: FastAPI, settings: Settings, mailer: MemoryMailer
) -> None:
    await confirm(client, app, ROOT_EMAIL)
    root = await sign_in(client, ROOT_EMAIL, ROOT_PASSWORD)
    sent = len(mailer.outbox)

    assert "closed until its e-mail is confirmed" in await control_root(settings, "confirm", mailer)
    assert len(mailer.outbox) == sent + 1
    refused = await client.get(f"{API}/users/me", headers=root)
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "email_not_verified"
    assert (await client.post(f"{API}/auth/refresh")).status_code == 401

    await confirm(client, app, ROOT_EMAIL)
    assert (await me(client, await sign_in(client, ROOT_EMAIL, ROOT_PASSWORD)))[
        "email"
    ] == ROOT_EMAIL
