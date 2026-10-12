"""Accounts: registration with confirmation by e-mail, roles, the root and what it manages."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError

from app.auth.bootstrap import BootstrapError, ensure_accounts
from app.auth.models import OFFICIAL_USER_ID, EmailVerification, RefreshToken, User
from app.auth.service import AuthService
from app.core.config import Settings
from app.core.db import Database, utcnow
from app.core.errors import NotFoundError, UnauthorizedError
from app.core.mail import MemoryMailer
from app.core.security import hash_password
from scripts.roles import set_role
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
        json={"email": email, "displayName": "Anna", **extra},
    )


async def me(client: httpx.AsyncClient, headers: Headers) -> dict[str, Any]:
    body: dict[str, Any] = (await client.get(f"{API}/users/me", headers=headers)).json()
    return body


async def account(client: httpx.AsyncClient, root: Headers, email: str) -> dict[str, Any]:
    page = (await client.get(f"{API}/access/users", headers=root, params={"q": email})).json()
    found: dict[str, Any] = next(item for item in page["items"] if item["email"] == email)
    return found


# ------------------------------------------------------- registration and confirmation


async def test_the_password_is_chosen_after_opening_the_mailed_link(
    client: httpx.AsyncClient, app: FastAPI, mailer: MemoryMailer
) -> None:
    created = await sign_up(client, "Anna@Example.com")
    assert created.status_code == 201
    assert created.json() == {"email": "anna@example.com", "verificationRequired": True}
    # Registering gives no session: neither a token nor a cookie.
    assert "set-cookie" not in created.headers

    # There is no password to sign in with yet, whatever is tried.
    for guess in (PASSWORD, "!", ""):
        refused = await client.post(
            f"{API}/auth/login", json={"email": "anna@example.com", "password": guess}
        )
        assert refused.status_code == 401
        assert refused.json()["error"]["code"] == "invalid_credentials"

    mail = mailer.last_to("anna@example.com")
    assert "http://testserver/verify-email?token=" in mail.text
    assert "choose a password" in mail.text
    token = token_mailed_to(app, "anna@example.com")

    # The page behind the link asks what the link is for; asking does not use it up.
    for _ in range(2):
        asked = await client.post(f"{API}/auth/verification", json={"token": token})
        assert asked.json() == {"email": "anna@example.com", "passwordRequired": True}

    confirmed = await client.post(
        f"{API}/auth/verify-email", json={"token": token, "password": PASSWORD}
    )
    assert confirmed.status_code == 200
    # Whoever chose the password is signed in: an access token and the session cookie.
    session = confirmed.json()["session"]
    assert session["user"]["email"] == "anna@example.com"
    cookie = confirmed.headers["set-cookie"].lower()
    assert "fml_refresh=" in cookie and "httponly" in cookie and "samesite=strict" in cookie
    headers = {"Authorization": f"Bearer {session['accessToken']}"}
    assert (await me(client, headers))["role"] == "student"
    assert (await client.post(f"{API}/auth/refresh")).status_code == 200

    # And the password works from another browser.
    async with new_client(app) as browser:
        await sign_in(browser, "anna@example.com")


async def test_registering_never_asks_for_a_password(client: httpx.AsyncClient) -> None:
    # A page of the previous release, still open in somebody's tab.
    old = await client.post(
        f"{API}/auth/register",
        json={"email": LEARNER_EMAIL, "password": PASSWORD, "displayName": "Anna"},
    )
    assert old.status_code == 422


async def test_a_password_is_required_to_finish_registering(
    client: httpx.AsyncClient, app: FastAPI
) -> None:
    await sign_up(client, LEARNER_EMAIL)
    token = token_mailed_to(app, LEARNER_EMAIL)

    without = await client.post(f"{API}/auth/verify-email", json={"token": token})
    assert without.status_code == 422
    assert without.json()["error"]["code"] == "password_required"
    short = await client.post(f"{API}/auth/verify-email", json={"token": token, "password": "1234"})
    assert short.status_code == 422

    # Neither attempt confirmed the address or spent the link.
    database: Database = app.state.db
    async with database.session_factory() as session:
        user = await session.scalar(select(User).where(User.email == LEARNER_EMAIL))
        assert user is not None and user.email_verified_at is None
        assert user.password_hash == "!"
    await confirm(client, app, LEARNER_EMAIL, PASSWORD)


async def test_whoever_typed_the_address_cannot_set_its_password(
    client: httpx.AsyncClient, app: FastAPI, mailer: MemoryMailer
) -> None:
    """The reason the password is not asked for at registration: an account made for
    somebody else's address used to carry the password of whoever made it."""
    async with new_client(app) as stranger:
        assert (await sign_up(stranger, LEARNER_EMAIL)).status_code == 201
        # The stranger holds nothing: no session, no password, and the link went elsewhere.
        assert (await stranger.post(f"{API}/auth/refresh")).status_code == 401
        guess = await stranger.post(
            f"{API}/auth/verify-email", json={"token": "x" * 43, "password": "stranger's own"}
        )
        assert guess.json()["error"]["code"] == "invalid_verification_token"

    # The owner of the mailbox opens the link and the account is theirs alone.
    await confirm(client, app, LEARNER_EMAIL, PASSWORD)
    async with new_client(app) as stranger:
        refused = await stranger.post(
            f"{API}/auth/login", json={"email": LEARNER_EMAIL, "password": "stranger's own"}
        )
        assert refused.status_code == 401
        # Asking again for the same address changes nothing and mails nothing.
        sent = len(mailer.outbox)
        assert (await sign_up(stranger, LEARNER_EMAIL, role="teacher")).status_code == 201
        assert len(mailer.outbox) == sent
    assert (await me(client, await sign_in(client, LEARNER_EMAIL)))["role"] == "student"


async def test_the_answer_does_not_tell_whether_an_address_is_registered(
    client: httpx.AsyncClient, app: FastAPI
) -> None:
    await register(client, "taken@example.com")
    await sign_up(client, "waiting@example.com")
    answers = []
    for email in ("new@example.com", "waiting@example.com", "taken@example.com", ROOT_EMAIL):
        response = await sign_up(client, email)
        body = response.json()
        assert body.pop("email") == email
        answers.append((response.status_code, body, "set-cookie" in response.headers))
    assert len(set(map(repr, answers))) == 1
    assert answers[0][0] == 201


async def test_asking_again_before_the_link_is_opened_replaces_the_request(
    client: httpx.AsyncClient, app: FastAPI, mailer: MemoryMailer
) -> None:
    await sign_up(client, LEARNER_EMAIL, role="student")
    first = token_mailed_to(app, LEARNER_EMAIL)
    again = await client.post(
        f"{API}/auth/register",
        json={"email": LEARNER_EMAIL, "displayName": "Anya", "locale": "ru", "role": "teacher"},
    )
    assert again.status_code == 201
    mail = mailer.last_to(LEARNER_EMAIL)
    assert mail.subject == "Завершите регистрацию в ProjectMusic" and "Anya" in mail.text
    assert token_mailed_to(app, LEARNER_EMAIL) != first

    session = (await confirm(client, app, LEARNER_EMAIL, PASSWORD))["session"]
    assert (session["user"]["displayName"], session["user"]["role"]) == ("Anya", "teacher")
    database: Database = app.state.db
    async with database.session_factory() as session_:
        accounts = list(await session_.scalars(select(User).where(User.email == LEARNER_EMAIL)))
        assert len(accounts) == 1


async def test_a_link_does_not_change_a_password_that_exists(
    client: httpx.AsyncClient, app: FastAPI
) -> None:
    # The root has its password from the installation's settings.
    token = token_mailed_to(app, ROOT_EMAIL)
    asked = await client.post(f"{API}/auth/verification", json={"token": token})
    assert asked.json() == {"email": ROOT_EMAIL, "passwordRequired": False}

    refused = await client.post(
        f"{API}/auth/verify-email", json={"token": token, "password": "a password of mine"}
    )
    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "password_not_expected"

    confirmed = await client.post(f"{API}/auth/verify-email", json={"token": token})
    # Confirmed, and not signed in: this request proved nothing but access to the mailbox.
    assert confirmed.status_code == 200 and confirmed.json() == {"session": None}
    assert "set-cookie" not in confirmed.headers
    wrong = await client.post(
        f"{API}/auth/login", json={"email": ROOT_EMAIL, "password": "a password of mine"}
    )
    assert wrong.status_code == 401
    await sign_in(client, ROOT_EMAIL, ROOT_PASSWORD)


async def test_two_links_of_one_account_set_the_password_once(
    client: httpx.AsyncClient, app: FastAPI
) -> None:
    await sign_up(client, LEARNER_EMAIL)
    first = token_mailed_to(app, LEARNER_EMAIL)
    await client.post(f"{API}/auth/resend-verification", json={"email": LEARNER_EMAIL})
    second = token_mailed_to(app, LEARNER_EMAIL)

    await client.post(f"{API}/auth/verify-email", json={"token": second, "password": PASSWORD})
    late = await client.post(
        f"{API}/auth/verify-email", json={"token": first, "password": "another password"}
    )
    assert late.json()["error"]["code"] == "invalid_verification_token"
    async with new_client(app) as browser:
        await sign_in(browser, LEARNER_EMAIL, PASSWORD)


async def test_an_account_from_before_keeps_its_password_and_only_confirms(
    client: httpx.AsyncClient, app: FastAPI, settings: Settings, mailer: MemoryMailer
) -> None:
    """Registered by the previous release, with a password, and not confirmed yet."""
    database: Database = app.state.db
    await sign_up(client, LEARNER_EMAIL)
    async with database.session_factory() as session:
        user = await session.scalar(select(User).where(User.email == LEARNER_EMAIL))
        assert user is not None
        user.password_hash = hash_password(PASSWORD)
        await session.commit()

    refused = await client.post(
        f"{API}/auth/login", json={"email": LEARNER_EMAIL, "password": PASSWORD}
    )
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "email_not_verified"
    # Registering the address again does not take the account over...
    sent = len(mailer.outbox)
    await sign_up(client, LEARNER_EMAIL, role="teacher")
    assert len(mailer.outbox) == sent
    # ...and its owner can still ask for the link, which now only confirms.
    await client.post(f"{API}/auth/resend-verification", json={"email": LEARNER_EMAIL})
    assert "choose a password" not in mailer.last_to(LEARNER_EMAIL).text
    assert (await confirm(client, app, LEARNER_EMAIL)) == {"session": None}
    assert (await me(client, await sign_in(client, LEARNER_EMAIL)))["role"] == "student"


async def test_the_confirmation_mail_speaks_the_language_of_the_account(
    client: httpx.AsyncClient, mailer: MemoryMailer
) -> None:
    await sign_up(client, "ivan@example.com", locale="ru")
    assert mailer.last_to("ivan@example.com").subject == "Завершите регистрацию в ProjectMusic"
    # An account that has a password is asked only to confirm.
    assert mailer.last_to(ROOT_EMAIL).subject == "Confirm your e-mail for ProjectMusic"


async def test_a_confirmation_link_works_once(client: httpx.AsyncClient, app: FastAPI) -> None:
    await sign_up(client, LEARNER_EMAIL)
    body = {"token": token_mailed_to(app, LEARNER_EMAIL), "password": PASSWORD}
    assert (await client.post(f"{API}/auth/verify-email", json=body)).status_code == 200
    for path in ("verify-email", "verification"):
        again = await client.post(
            f"{API}/auth/{path}", json=body if path != "verification" else {"token": body["token"]}
        )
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
    token = token_mailed_to(app, LEARNER_EMAIL)
    expired = await client.post(
        f"{API}/auth/verify-email", json={"token": token, "password": PASSWORD}
    )
    assert expired.json()["error"]["code"] == "invalid_verification_token"
    asked = await client.post(f"{API}/auth/verification", json={"token": token})
    assert asked.json()["error"]["code"] == "invalid_verification_token"


async def test_the_link_can_be_sent_again_and_the_old_one_stops_working(
    client: httpx.AsyncClient, app: FastAPI, mailer: MemoryMailer
) -> None:
    await sign_up(client, LEARNER_EMAIL)
    first = token_mailed_to(app, LEARNER_EMAIL)
    resent = await client.post(f"{API}/auth/resend-verification", json={"email": LEARNER_EMAIL})
    assert resent.status_code == 204
    second = token_mailed_to(app, LEARNER_EMAIL)
    assert second != first

    fresh = await client.post(
        f"{API}/auth/verify-email", json={"token": second, "password": PASSWORD}
    )
    assert fresh.status_code == 200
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
        # Registering the address again is no way around the pause.
        await sign_up(client, LEARNER_EMAIL)
    finally:
        app.state.settings = settings
    assert len(mailer.outbox) == sent


# ---------------------------------------------------------------------------- handles


async def handle_of(client: httpx.AsyncClient, app: FastAPI, email: str) -> str:
    """Finish registering (open the link, choose a password) and read the handle."""
    session = (await confirm(client, app, email, PASSWORD))["session"]
    handle: str = session["user"]["handle"]
    return handle


async def asked(client: httpx.AsyncClient, **params: str) -> dict[str, Any]:
    response = await client.get(f"{API}/auth/handle", params=params)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def test_an_account_gets_a_handle_made_from_its_name(
    client: httpx.AsyncClient, app: FastAPI
) -> None:
    """The handle is what the addresses of an author's courses start with."""
    assert (
        await sign_up(client, "one@example.com", displayName="Анна Каренина")
    ).status_code == 201
    assert await handle_of(client, app, "one@example.com") == "anna-karenina"
    # Somebody of the same name comes later: theirs is numbered.
    async with new_client(app) as browser:
        await sign_up(browser, "two@example.com", displayName="Anna Karenina")
        assert await handle_of(browser, app, "two@example.com") == "anna-karenina-2"
    # A name with nothing in it to make a handle of, and one that is a page's.
    async with new_client(app) as browser:
        await sign_up(browser, "three@example.com", displayName="三和弦")
        assert await handle_of(browser, app, "three@example.com") == "user-2"
    async with new_client(app) as browser:
        await sign_up(browser, "four@example.com", displayName="Studio")
        assert await handle_of(browser, app, "four@example.com") == "studio-2"
    async with new_client(app) as browser:
        await sign_up(browser, "five@example.com", displayName="Ян")
        assert await handle_of(browser, app, "five@example.com") == "yan"


async def test_the_handle_can_be_chosen_when_registering_if_it_is_free(
    client: httpx.AsyncClient, app: FastAPI, mailer: MemoryMailer
) -> None:
    assert (await sign_up(client, "one@example.com", handle="maestro")).status_code == 201
    assert await handle_of(client, app, "one@example.com") == "maestro"

    sent = len(mailer.outbox)
    async with new_client(app) as browser:
        taken = await sign_up(browser, "two@example.com", handle="maestro")
        assert taken.status_code == 409 and taken.json()["error"]["code"] == "handle_taken"
        reserved = await sign_up(browser, "two@example.com", handle="studio")
        assert reserved.status_code == 422
        assert reserved.json()["error"]["code"] == "handle_reserved"
        for malformed in ("Maestro", "ma", "a" * 33, "two words", "-x-", "x--y", "маэстро", "a/b"):
            refused = await sign_up(browser, "two@example.com", handle=malformed)
            assert refused.status_code == 422, malformed
            assert refused.json()["error"]["code"] == "validation_error", malformed
    # None of those registered anybody.
    assert len(mailer.outbox) == sent
    database: Database = app.state.db
    async with database.session_factory() as session:
        assert await session.scalar(select(User).where(User.email == "two@example.com")) is None


async def test_the_registration_form_can_ask_about_a_handle(
    client: httpx.AsyncClient, app: FastAPI
) -> None:
    # Before anybody has it: the name suggests it, and it can be had.
    assert await asked(client, name="Анна") == {"handle": "anna", "available": True, "reason": None}
    assert await asked(client, handle="anna") == {
        "handle": "anna",
        "available": True,
        "reason": None,
    }
    await register(client)  # takes "anna"
    assert await asked(client, name="Anna") == {
        "handle": "anna-2",
        "available": True,
        "reason": None,
    }
    for handle, reason in (
        ("anna", "taken"),
        ("ANNA", "taken"),  # typed in capitals: looked up as it would be stored
        ("root", "taken"),  # the root account of the installation has it
        ("studio", "reserved"),
        ("an", "invalid"),
        ("a b", "invalid"),
        ("анна", "invalid"),
    ):
        answer = await asked(client, handle=handle)
        assert (answer["available"], answer["reason"]) == (False, reason), handle
    # No name at all still gets a suggestion.
    assert (await asked(client))["available"] is True


async def test_namesakes_registering_at_the_same_moment_each_get_an_account(
    app: FastAPI, client: httpx.AsyncClient, mailer: MemoryMailer
) -> None:
    """Their handles are made from the same name. The one who lost the race for a
    handle used to be left without an account, and without a word about it."""
    emails = [f"namesake{number}@example.com" for number in range(6)]

    async def one(email: str) -> int:
        async with new_client(app) as browser:
            return (await sign_up(browser, email, displayName="Namesake")).status_code

    assert await asyncio.gather(*(one(email) for email in emails)) == [201] * 6
    database: Database = app.state.db
    async with database.session_factory() as session:
        rows = await session.execute(
            select(User.email, User.handle).where(User.display_name == "Namesake")
        )
        registered = dict(rows.all())
    assert sorted(registered) == emails
    assert sorted(registered.values()) == ["namesake", *(f"namesake-{n}" for n in range(2, 7))]
    # And each was mailed its link.
    for email in emails:
        assert "verify-email?token=" in mailer.last_to(email).text


async def test_a_handle_is_never_changed_afterwards(
    client: httpx.AsyncClient, app: FastAPI, auth: Headers
) -> None:
    assert (await me(client, auth))["handle"] == "anna"
    for claim in ({"handle": "maestro"}, {"handle": "anna"}):
        assert (await client.patch(f"{API}/users/me", headers=auth, json=claim)).status_code == 422
    # A new display name is a new name, at the same address.
    renamed = await client.patch(f"{API}/users/me", headers=auth, json={"displayName": "Maestro"})
    assert (renamed.json()["displayName"], renamed.json()["handle"]) == ("Maestro", "anna")

    # Registering the address again does not rename the account either, whatever is
    # asked for; and its own handle is "taken" for it as for anybody.
    async with new_client(app) as browser:
        again = await sign_up(browser, LEARNER_EMAIL, handle="maestro")
        assert again.status_code == 201
        own = await sign_up(browser, LEARNER_EMAIL, handle="anna")
        assert own.status_code == 409 and own.json()["error"]["code"] == "handle_taken"
    assert (await me(client, auth))["handle"] == "anna"


async def test_until_the_link_is_opened_the_handle_can_still_be_chosen_again(
    client: httpx.AsyncClient, app: FastAPI
) -> None:
    await sign_up(client, LEARNER_EMAIL, handle="first-try")
    # Registered again with another handle: the newest request is the one that counts...
    assert (await sign_up(client, LEARNER_EMAIL, handle="second-try")).status_code == 201
    assert (await asked(client, handle="first-try"))["available"] is True
    # ...and asking again without naming one keeps what it had, as does naming the same.
    assert (await sign_up(client, LEARNER_EMAIL)).status_code == 201
    assert (await sign_up(client, LEARNER_EMAIL, handle="second-try")).status_code == 201
    assert await handle_of(client, app, LEARNER_EMAIL) == "second-try"


async def test_the_accounts_an_installation_starts_with_have_handles(
    client: httpx.AsyncClient, root: Headers, author: Headers
) -> None:
    assert (await me(client, root))["handle"] == "root"
    # The official account is named after the product, and its handle with it.
    assert (await me(client, author))["handle"] == "projectmusic"
    listed = await account(client, root, OFFICIAL_EMAIL)
    assert listed["handle"] == "projectmusic"


# ------------------------------------------------------------------------------ roles


async def test_the_role_is_chosen_at_registration(client: httpx.AsyncClient, app: FastAPI) -> None:
    student = await me(client, await register(client, "student@example.com"))
    assert student["role"] == "student" and student["permissions"] == []
    # For clients of the release in which roles were a set: the one role, as a list.
    assert student["roles"] == ["student"]

    async with new_client(app) as browser:
        teacher = await me(browser, await register(browser, "teacher@example.com", role="teacher"))
    # One role, not two: a teacher is not also listed as a student.
    assert teacher["role"] == "teacher" and teacher["roles"] == ["teacher"]


@pytest.mark.parametrize("role", ["admin", "root"])
async def test_only_student_and_teacher_can_be_chosen(client: httpx.AsyncClient, role: str) -> None:
    assert (await sign_up(client, "eve@example.com", role=role)).status_code == 422


async def test_a_role_cannot_be_claimed_through_the_profile(
    client: httpx.AsyncClient, auth: Headers
) -> None:
    for claim in ({"role": "admin"}, {"roles": ["admin"]}, {"permissions": ["help.edit"]}):
        assert (await client.patch(f"{API}/users/me", headers=auth, json=claim)).status_code == 422
    assert (await me(client, auth))["role"] == "student"


async def test_a_student_can_become_a_teacher_later(
    client: httpx.AsyncClient, auth: Headers
) -> None:
    upgraded = await client.post(f"{API}/users/me/teacher", headers=auth)
    assert upgraded.json()["role"] == "teacher"
    # Doing it twice changes nothing.
    again = await client.post(f"{API}/users/me/teacher", headers=auth)
    assert again.json()["role"] == "teacher"


async def test_only_a_student_becomes_a_teacher_by_themselves(
    client: httpx.AsyncClient, root: Headers, auth: Headers
) -> None:
    learner = await account(client, root, LEARNER_EMAIL)
    await client.put(
        f"{API}/access/users/{learner['id']}/role", headers=root, json={"role": "admin"}
    )
    # It would cost the admin their role: that is root's decision, not a button's.
    refused = await client.post(f"{API}/users/me/teacher", headers=auth)
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "not_a_student"
    assert (await me(client, auth))["role"] == "admin"
    assert (await client.post(f"{API}/users/me/teacher", headers=root)).status_code == 409


# ------------------------------------------------------------------------- the root


async def test_the_root_is_created_at_first_start(client: httpx.AsyncClient, root: Headers) -> None:
    account = await me(client, root)
    assert account["email"] == ROOT_EMAIL
    # Root, and nothing else: it runs the installation, it does not author.
    assert account["role"] == "root"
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
        roots = list(await session.scalars(select(User).where(User.role == "root")))
        assert len(roots) == 1
        assert await session.scalar(select(User).where(User.email == changed.root_email)) is None


async def test_the_database_refuses_a_second_root(
    client: httpx.AsyncClient, app: FastAPI, auth: Headers
) -> None:
    database: Database = app.state.db
    async with database.session_factory() as session:
        learner = await session.scalar(select(User).where(User.email == LEARNER_EMAIL))
        assert learner is not None
        learner.role = "root"
        with pytest.raises(IntegrityError, match="uq_users_single_root"):
            await session.commit()


async def test_the_database_refuses_a_role_it_does_not_know(
    client: httpx.AsyncClient, app: FastAPI, auth: Headers
) -> None:
    database: Database = app.state.db
    async with database.session_factory() as session:
        learner = await session.scalar(select(User).where(User.email == LEARNER_EMAIL))
        assert learner is not None
        learner.role = "owner"
        with pytest.raises(IntegrityError, match="ck_users_known_role"):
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
    # It is the root now, and no longer the teacher it registered as.
    assert promoted["role"] == "root"


async def test_the_official_account_is_a_teacher_with_its_own_credentials(
    client: httpx.AsyncClient, author: Headers
) -> None:
    account = await me(client, author)
    assert (account["id"], account["email"]) == (str(OFFICIAL_USER_ID), OFFICIAL_EMAIL)
    assert account["role"] == "teacher"


async def test_the_official_account_is_named_after_the_product(
    client: httpx.AsyncClient,
    app: FastAPI,
    author: Headers,
    settings: Settings,
    mailer: MemoryMailer,
) -> None:
    database: Database = app.state.db
    assert (await me(client, author))["displayName"] == settings.app_name == "ProjectMusic"

    # An installation that still carries the product's former name is renamed at start...
    async with database.session_factory() as session, session.begin():
        official = await session.get(User, OFFICIAL_USER_ID)
        assert official is not None
        official.display_name = "FiftyMinutesLearn"
    await ensure_accounts(database.session_factory, settings, mailer)
    assert (await me(client, author))["displayName"] == "ProjectMusic"

    # ...to whatever the installation is called, and a name somebody chose is left alone.
    renamed = settings.model_copy(update={"app_name": "Solfeggio School"})
    async with database.session_factory() as session, session.begin():
        official = await session.get(User, OFFICIAL_USER_ID)
        assert official is not None
        official.display_name = "FiftyMinutesLearn"
    await ensure_accounts(database.session_factory, renamed, mailer)
    assert (await me(client, author))["displayName"] == "Solfeggio School"
    await ensure_accounts(database.session_factory, settings, mailer)
    assert (await me(client, author))["displayName"] == "Solfeggio School"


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
    role_url = f"{API}/access/users/{learner['id']}/role"
    permissions_url = f"{API}/access/users/{learner['id']}/permissions"

    # Make the learner an ordinary admin: still not allowed to manage anyone.
    promoted = await client.put(role_url, headers=root, json={"role": "admin"})
    assert promoted.json()["role"] == "admin"
    assert "roles" not in promoted.json()
    assert promoted.json()["permissions"] == []
    for method, url, body in [
        ("GET", f"{API}/access/users", None),
        ("PUT", role_url, {"role": "teacher"}),
        ("PUT", permissions_url, {"permissions": ["help.edit"]}),
    ]:
        refused = await client.request(method, url, headers=auth, json=body)
        assert refused.status_code == 403, (method, url)
        assert refused.json()["error"]["code"] == "root_required"
        assert (await client.request(method, url, json=body)).status_code == 401

    # No new sign-in is needed for a change to take effect: the account is read per request.
    assert (await me(client, auth))["role"] == "admin"


async def test_a_new_role_replaces_the_old_one(
    client: httpx.AsyncClient, app: FastAPI, root: Headers, auth: Headers
) -> None:
    learner = await account(client, root, LEARNER_EMAIL)
    role_url = f"{API}/access/users/{learner['id']}/role"

    await client.post(f"{API}/users/me/teacher", headers=auth)
    assert (await client.get(f"{API}/authoring", headers=auth)).status_code == 200

    # An admin is not a teacher as well: the studio closes with the change.
    assert (await client.put(role_url, headers=root, json={"role": "admin"})).status_code == 200
    closed = await client.get(f"{API}/authoring", headers=auth)
    assert closed.status_code == 403 and closed.json()["error"]["code"] == "teacher_required"
    assert (await client.get(f"{API}/moderation/cases", headers=auth)).status_code == 200

    # And back: a teacher does not moderate.
    assert (await client.put(role_url, headers=root, json={"role": "teacher"})).status_code == 200
    assert (await client.get(f"{API}/moderation/cases", headers=auth)).status_code == 403
    assert (await client.get(f"{API}/authoring", headers=auth)).status_code == 200

    # The set of roles of the previous release is not accepted any more.
    old = await client.put(
        f"{API}/access/users/{learner['id']}/roles", headers=root, json={"roles": ["student"]}
    )
    assert old.status_code in (404, 405)
    several = await client.put(role_url, headers=root, json={"role": ["teacher", "admin"]})
    assert several.status_code == 422


async def test_root_decides_what_each_admin_may_do(
    client: httpx.AsyncClient, root: Headers, auth: Headers
) -> None:
    learner = await account(client, root, LEARNER_EMAIL)
    permissions_url = f"{API}/access/users/{learner['id']}/permissions"
    role_url = f"{API}/access/users/{learner['id']}/role"

    # Permissions are attributes of admins: a student cannot hold any.
    early = await client.put(
        permissions_url, headers=root, json={"permissions": ["moderation.users.decide"]}
    )
    assert early.status_code == 409 and early.json()["error"]["code"] == "not_an_admin"

    await client.put(role_url, headers=root, json={"role": "admin"})
    granted = await client.put(
        permissions_url, headers=root, json={"permissions": ["moderation.users.decide"]}
    )
    assert granted.json()["permissions"] == ["moderation.users.decide"]
    assert (await me(client, auth))["permissions"] == ["moderation.users.decide"]

    unknown = await client.put(permissions_url, headers=root, json={"permissions": ["all"]})
    assert unknown.status_code == 422

    # Taking the admin role away takes the permissions with it, for good.
    await client.put(role_url, headers=root, json={"role": "student"})
    assert (await me(client, auth))["permissions"] == []
    restored = await client.put(role_url, headers=root, json={"role": "admin"})
    assert restored.json()["permissions"] == []


async def test_the_root_role_can_be_neither_given_nor_taken(
    client: httpx.AsyncClient, root: Headers, auth: Headers
) -> None:
    learner = await account(client, root, LEARNER_EMAIL)
    given = await client.put(
        f"{API}/access/users/{learner['id']}/role", headers=root, json={"role": "root"}
    )
    assert given.status_code == 422

    itself = await account(client, root, ROOT_EMAIL)
    for path, body in [
        ("role", {"role": "student"}),
        ("permissions", {"permissions": []}),
    ]:
        taken = await client.put(
            f"{API}/access/users/{itself['id']}/{path}", headers=root, json=body
        )
        assert taken.status_code == 403
        assert taken.json()["error"]["code"] == "root_immutable"
    assert (await me(client, root))["role"] == "root"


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


async def test_the_role_can_be_set_from_the_server(
    client: httpx.AsyncClient, auth: Headers, settings: Settings
) -> None:
    line = await set_role(settings, LEARNER_EMAIL.upper(), "admin")
    assert line == f"{LEARNER_EMAIL} is now: admin"
    assert (await me(client, auth))["role"] == "admin"

    await set_role(settings, LEARNER_EMAIL, "student")
    assert (await me(client, auth))["role"] == "student"

    with pytest.raises(NotFoundError):
        await set_role(settings, "nobody@example.com", "admin")
    with pytest.raises(ValueError, match="cannot be given"):
        await set_role(settings, LEARNER_EMAIL, "root")


async def test_the_root_keeps_its_role_whatever_the_console_says(
    client: httpx.AsyncClient, root: Headers, settings: Settings
) -> None:
    with pytest.raises(ValueError, match="keeps its role"):
        await set_role(settings, ROOT_EMAIL, "student")
    assert (await me(client, root))["role"] == "root"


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
