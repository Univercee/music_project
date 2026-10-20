"""Passwords chosen and chosen again, wrong ones that slow the next, and the second
factor of the accounts that manage others."""

from __future__ import annotations

import re
import time
from collections.abc import Iterator

import httpx
import pytest
from fastapi import FastAPI

from app.auth import second_factor
from app.core.mail import MemoryMailer
from scripts.roles import reset_second_factor, set_role
from tests.conftest import LEARNER_EMAIL, PASSWORD, ROOT_EMAIL, ROOT_PASSWORD, new_client, sign_in

API = "/api/v1"
Headers = dict[str, str]


def link_token(mailer: MemoryMailer, email: str, path: str) -> str:
    found = re.search(rf"/{path}\?token=([\w.~%-]+)", mailer.last_to(email).text)
    assert found, f"no /{path} link in the mail"
    return found.group(1)


async def login(
    client: httpx.AsyncClient, email: str, password: str, code: str | None = None
) -> httpx.Response:
    body = {"email": email, "password": password}
    if code is not None:
        body["code"] = code
    return await client.post(f"{API}/auth/login", json=body)


@pytest.fixture
def factor_required(app: FastAPI) -> Iterator[None]:
    """The installation as production has it: managers need a second factor."""
    settings = app.state.settings
    app.state.settings = settings.model_copy(update={"require_second_factor": True})
    yield
    app.state.settings = settings


async def set_up_factor(client: httpx.AsyncClient, headers: Headers) -> tuple[str, list[str]]:
    begun = await client.post(f"{API}/auth/second-factor/setup", headers=headers)
    assert begun.status_code == 200, begun.text
    secret = begun.json()["secret"]
    assert begun.json()["uri"].startswith("otpauth://totp/")
    code = second_factor.code_at(secret, second_factor.step_of())
    enabled = await client.post(
        f"{API}/auth/second-factor/enable", headers=headers, json={"code": code}
    )
    assert enabled.status_code == 200, enabled.text
    return secret, enabled.json()["recoveryCodes"]


def next_code(secret: str) -> str:
    """A code the account has not used yet: the one of the next step."""
    return second_factor.code_at(secret, second_factor.step_of(time.time() + second_factor.PERIOD))


# ------------------------------------------------------------- changing it


async def test_the_owner_changes_the_password_and_every_other_session_ends(
    client: httpx.AsyncClient, app: FastAPI, auth: Headers, mailer: MemoryMailer
) -> None:
    async with new_client(app) as phone:
        await sign_in(phone, LEARNER_EMAIL)
        wrong = await client.post(
            f"{API}/auth/password",
            headers=auth,
            json={"currentPassword": "not it", "newPassword": "another good one"},
        )
        assert wrong.status_code == 403 and wrong.json()["error"]["code"] == "wrong_password"
        changed = await client.post(
            f"{API}/auth/password",
            headers=auth,
            json={"currentPassword": PASSWORD, "newPassword": "another good one"},
        )
        assert changed.status_code == 200, changed.text
        # This browser goes on with the session it got; the phone is out.
        assert (await client.post(f"{API}/auth/refresh")).status_code == 200
        assert (await phone.post(f"{API}/auth/refresh")).status_code == 401
    assert (await login(client, LEARNER_EMAIL, "another good one")).status_code == 200
    assert "password" in mailer.last_to(LEARNER_EMAIL).subject.lower()


async def test_a_password_too_common_or_too_short_for_a_manager_is_refused(
    client: httpx.AsyncClient, root: Headers
) -> None:
    for new, problem in (
        ("password123!", "password_too_common"),
        ("only eleven", "password_too_short"),
    ):
        refused = await client.post(
            f"{API}/auth/password",
            headers=root,
            json={"currentPassword": ROOT_PASSWORD, "newPassword": new},
        )
        assert refused.status_code == 422 and refused.json()["error"]["code"] == problem


# ------------------------------------------------------------ forgetting it


async def test_a_forgotten_password_is_chosen_anew_through_the_mail(
    client: httpx.AsyncClient, app: FastAPI, auth: Headers, mailer: MemoryMailer
) -> None:
    asked = await client.post(f"{API}/auth/password-reset", json={"email": LEARNER_EMAIL})
    assert asked.status_code == 204
    token = link_token(mailer, LEARNER_EMAIL, "reset-password")
    whose = await client.post(f"{API}/auth/password-reset/verification", json={"token": token})
    assert whose.json()["email"] == LEARNER_EMAIL
    # Not a link to confirm the address with.
    assert (await client.post(f"{API}/auth/verification", json={"token": token})).status_code == 400
    chosen = await client.post(
        f"{API}/auth/password-reset/confirm", json={"token": token, "password": "brand new words"}
    )
    assert chosen.status_code == 204
    # Once only, and every session ended.
    again = await client.post(
        f"{API}/auth/password-reset/confirm", json={"token": token, "password": "brand new words"}
    )
    assert again.status_code == 400
    assert (await client.post(f"{API}/auth/refresh")).status_code == 401
    assert (await login(client, LEARNER_EMAIL, PASSWORD)).status_code == 401
    assert (await login(client, LEARNER_EMAIL, "brand new words")).status_code == 200


async def test_asking_for_an_unknown_address_looks_the_same_and_mails_nothing(
    client: httpx.AsyncClient, mailer: MemoryMailer
) -> None:
    sent = len(mailer.outbox)
    asked = await client.post(f"{API}/auth/password-reset", json={"email": "nobody@example.com"})
    assert asked.status_code == 204 and len(mailer.outbox) == sent


# ----------------------------------------------------------- wrong passwords


async def test_wrong_passwords_in_a_row_make_the_account_wait_from_any_address(
    client: httpx.AsyncClient, app: FastAPI, auth: Headers
) -> None:
    for _ in range(5):
        assert (await login(client, LEARNER_EMAIL, "guess")).status_code == 401
    async with new_client(app) as elsewhere:
        waiting = await login(elsewhere, LEARNER_EMAIL, PASSWORD)
    assert waiting.status_code == 429
    assert waiting.json()["error"]["details"]["retry_after_seconds"] > 0


async def test_a_right_password_before_the_wait_counts_again_from_nothing(
    client: httpx.AsyncClient, auth: Headers
) -> None:
    for _ in range(4):
        await login(client, LEARNER_EMAIL, "guess")
    assert (await login(client, LEARNER_EMAIL, PASSWORD)).status_code == 200
    for _ in range(4):
        await login(client, LEARNER_EMAIL, "guess")
    assert (await login(client, LEARNER_EMAIL, PASSWORD)).status_code == 200


# ------------------------------------------------------------- second factor


async def test_with_a_second_factor_the_password_alone_does_not_sign_in(
    client: httpx.AsyncClient, root: Headers, mailer: MemoryMailer
) -> None:
    secret, codes = await set_up_factor(client, root)
    assert len(codes) == 10
    # The owner is told, in the language of the account.
    assert "second factor was set up" in mailer.last_to(ROOT_EMAIL).subject
    without = await login(client, ROOT_EMAIL, ROOT_PASSWORD)
    assert (
        without.status_code == 401 and without.json()["error"]["code"] == "second_factor_required"
    )
    wrong = await login(client, ROOT_EMAIL, ROOT_PASSWORD, "000000")
    assert wrong.status_code == 401 and wrong.json()["error"]["code"] == "wrong_code"
    code = next_code(secret)
    assert (await login(client, ROOT_EMAIL, ROOT_PASSWORD, code)).status_code == 200
    # A code seen once is not taken again.
    assert (await login(client, ROOT_EMAIL, ROOT_PASSWORD, code)).status_code == 401


async def test_a_recovery_code_opens_the_account_once(
    client: httpx.AsyncClient, root: Headers
) -> None:
    _, codes = await set_up_factor(client, root)
    assert (await login(client, ROOT_EMAIL, ROOT_PASSWORD, codes[3])).status_code == 200
    assert (await login(client, ROOT_EMAIL, ROOT_PASSWORD, codes[3])).status_code == 401


async def test_wrong_codes_make_the_account_wait_even_with_the_right_password(
    client: httpx.AsyncClient, root: Headers
) -> None:
    await set_up_factor(client, root)
    for _ in range(5):
        await login(client, ROOT_EMAIL, ROOT_PASSWORD, "000000")
    assert (await login(client, ROOT_EMAIL, ROOT_PASSWORD, "000000")).status_code == 429


async def test_changes_to_accounts_need_the_code_too(
    client: httpx.AsyncClient, root: Headers, auth: Headers
) -> None:
    secret, _ = await set_up_factor(client, root)
    learner = (
        await client.get(f"{API}/access/users", headers=root, params={"q": LEARNER_EMAIL})
    ).json()
    url = f"{API}/access/users/{learner['items'][0]['id']}/role"
    refused = await client.put(url, headers=root, json={"role": "teacher"})
    assert (
        refused.status_code == 403 and refused.json()["error"]["code"] == "second_factor_required"
    )
    done = await client.put(
        url, headers={**root, "X-Confirm-Code": next_code(secret)}, json={"role": "teacher"}
    )
    assert done.status_code == 200, done.text


async def test_a_manager_without_a_factor_may_only_set_one_up(
    client: httpx.AsyncClient, root: Headers, factor_required: None
) -> None:
    me = await client.get(f"{API}/users/me", headers=root)
    assert me.status_code == 200 and me.json()["secondFactorRequired"] is True
    refused = await client.get(f"{API}/access/users", headers=root)
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "second_factor_setup_required"
    await set_up_factor(client, root)
    assert (await client.get(f"{API}/access/users", headers=root)).status_code == 200
    assert (await client.get(f"{API}/users/me", headers=root)).json()[
        "secondFactorRequired"
    ] is False


async def test_a_learner_needs_no_second_factor(
    client: httpx.AsyncClient, auth: Headers, factor_required: None
) -> None:
    me = await client.get(f"{API}/users/me", headers=auth)
    assert me.json()["secondFactorRequired"] is False
    assert (await client.get(f"{API}/progress", headers=auth)).status_code != 403


async def test_a_lost_factor_is_reset_from_the_server(
    client: httpx.AsyncClient, app: FastAPI, root: Headers, mailer: MemoryMailer
) -> None:
    await set_up_factor(client, root)
    line = await reset_second_factor(app.state.settings, ROOT_EMAIL)
    assert "no second factor" in line
    assert (await client.post(f"{API}/auth/refresh")).status_code == 401
    assert (await login(client, ROOT_EMAIL, ROOT_PASSWORD)).status_code == 200


async def test_the_secret_is_kept_sealed_in_the_database(
    client: httpx.AsyncClient, app: FastAPI, root: Headers
) -> None:
    secret, _ = await set_up_factor(client, root)
    from sqlalchemy import select

    from app.auth.models import User

    async with app.state.db.session_factory() as session:
        kept = await session.scalar(select(User.totp_secret).where(User.email == ROOT_EMAIL))
    assert kept and secret not in kept


# -------------------------------------------------------------- the account's own


async def test_signing_out_everywhere_ends_every_session(
    client: httpx.AsyncClient, app: FastAPI, auth: Headers
) -> None:
    async with new_client(app) as phone:
        await sign_in(phone, LEARNER_EMAIL)
        assert (await client.post(f"{API}/auth/logout-everywhere", headers=auth)).status_code == 204
        assert (await phone.post(f"{API}/auth/refresh")).status_code == 401
        assert (await client.post(f"{API}/auth/refresh")).status_code == 401


async def test_a_manager_hears_of_a_sign_in_from_a_new_address(
    client: httpx.AsyncClient, app: FastAPI, root: Headers, mailer: MemoryMailer
) -> None:
    transport = httpx.ASGITransport(app=app, client=("203.0.113.7", 1234))
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as abroad:
        assert (await login(abroad, ROOT_EMAIL, ROOT_PASSWORD)).status_code == 200
    assert "an address not seen before" in mailer.last_to(ROOT_EMAIL).subject
    # The same address again is nothing to tell.
    told = len(mailer.outbox)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as again:
        assert (await login(again, ROOT_EMAIL, ROOT_PASSWORD)).status_code == 200
    assert len(mailer.outbox) == told


async def test_the_database_at_dev_is_for_root_and_developers_given_it(
    client: httpx.AsyncClient, app: FastAPI, root: Headers, auth: Headers
) -> None:
    await set_role(app.state.settings, LEARNER_EMAIL, "developer")
    assert (await client.post(f"{API}/auth/dev-session", headers=auth)).status_code == 204
    assert (await client.get(f"{API}/auth/gate")).status_code == 204
    closed = await client.get(f"{API}/auth/gate", params={"tool": "database"})
    assert closed.status_code == 401
    learner = (
        await client.get(f"{API}/access/users", headers=root, params={"q": LEARNER_EMAIL})
    ).json()
    given = await client.put(
        f"{API}/access/users/{learner['items'][0]['id']}/permissions",
        headers=root,
        json={"permissions": ["tools.database"]},
    )
    assert given.status_code == 200, given.text
    assert (await client.get(f"{API}/auth/gate", params={"tool": "database"})).status_code == 204
