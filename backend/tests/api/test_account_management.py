"""Managing the accounts through the application (auth/management.py): root, and whom
root lets, create accounts and change them, each change confirmed with the password,
written to the journal, copied to the chat and told to the account's owner."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.auth.audit import AuditEvent
from app.auth.models import User
from app.core.db import Database
from app.core.mail import MemoryMailer
from app.core.notify import MemoryNotifier
from scripts.roles import set_role
from tests.conftest import (
    LEARNER_EMAIL,
    PASSWORD,
    ROOT_EMAIL,
    ROOT_PASSWORD,
    confirm,
    new_client,
    register,
    sign_in,
)

API = "/api/v1"
Headers = dict[str, str]
STAFF_PASSWORD = "a long password of the staff"


def without_confirmation(headers: Headers) -> Headers:
    return {key: value for key, value in headers.items() if key != "X-Confirm-Password"}


async def account(client: httpx.AsyncClient, headers: Headers, email: str) -> dict[str, Any]:
    found = await client.get(f"{API}/access/users", headers=headers, params={"q": email})
    [item] = [item for item in found.json()["items"] if item["email"] == email]
    return item


async def journal(client: httpx.AsyncClient, headers: Headers) -> list[dict[str, Any]]:
    answer = await client.get(f"{API}/access/audit", headers=headers)
    assert answer.status_code == 200, answer.text
    items: list[dict[str, Any]] = answer.json()["items"]
    return items


async def manager(app: FastAPI, client: httpx.AsyncClient, root: Headers, email: str) -> Headers:
    """A developer root gave `accounts.manage`, signed in and confirming with its password."""
    async with new_client(app) as browser:
        created = await client.post(
            f"{API}/access/users",
            headers=root,
            json={"email": email, "displayName": "Mila", "role": "developer"},
        )
        assert created.status_code == 201, created.text
        await confirm(browser, app, email, STAFF_PASSWORD, email.split("@")[0])
        granted = await client.put(
            f"{API}/access/users/{created.json()['id']}/permissions",
            headers=root,
            json={"permissions": ["accounts.manage"]},
        )
        assert granted.status_code == 200, granted.text
        headers = await sign_in(browser, email, STAFF_PASSWORD)
    return {**headers, "X-Confirm-Password": STAFF_PASSWORD}


# ------------------------------------------------------------------- creating


async def test_root_creates_an_admin_who_chooses_the_password_from_the_mail(
    client: httpx.AsyncClient, app: FastAPI, root: Headers, mailer: MemoryMailer
) -> None:
    created = await client.post(
        f"{API}/access/users",
        headers=root,
        json={"email": "Boris@Example.com", "displayName": "Boris", "role": "admin"},
    )
    assert created.status_code == 201, created.text
    assert created.json()["role"] == "admin" and not created.json()["emailVerified"]
    # Nobody knows a password yet: the owner chooses it through the link.
    refused = await client.post(
        f"{API}/auth/login", json={"email": "boris@example.com", "password": STAFF_PASSWORD}
    )
    assert refused.status_code == 401
    assert "/verify-email?token=" in mailer.last_to("boris@example.com").text
    async with new_client(app) as browser:
        confirmed = await confirm(browser, app, "boris@example.com", STAFF_PASSWORD, "boris")
    assert confirmed["session"]["user"]["role"] == "admin"


async def test_an_address_that_has_an_account_is_not_created_again(
    client: httpx.AsyncClient, root: Headers, auth: Headers
) -> None:
    again = await client.post(
        f"{API}/access/users",
        headers=root,
        json={"email": LEARNER_EMAIL, "displayName": "Anna", "role": "admin"},
    )
    assert again.status_code == 409 and again.json()["error"]["code"] == "email_taken"


async def test_root_is_never_created_and_a_guest_never_made(
    client: httpx.AsyncClient, root: Headers
) -> None:
    for role in ("root", "guest"):
        refused = await client.post(
            f"{API}/access/users",
            headers=root,
            json={"email": f"{role}2@example.com", "displayName": "X", "role": role},
        )
        assert refused.status_code == 422, role


# ------------------------------------------------------------- confirmation


async def test_every_change_needs_the_password_again(
    client: httpx.AsyncClient, root: Headers, auth: Headers
) -> None:
    learner = await account(client, root, LEARNER_EMAIL)
    url = f"{API}/access/users/{learner['id']}/role"
    bare = without_confirmation(root)
    missing = await client.put(url, headers=bare, json={"role": "teacher"})
    assert missing.status_code == 403 and missing.json()["error"]["code"] == "password_required"
    wrong = await client.put(
        url, headers={**bare, "X-Confirm-Password": "not it"}, json={"role": "teacher"}
    )
    assert wrong.status_code == 403 and wrong.json()["error"]["code"] == "wrong_password"
    assert (await account(client, root, LEARNER_EMAIL))["role"] == "student"
    # Reading needs no password: only changing does.
    assert (await client.get(f"{API}/access/users", headers=bare)).status_code == 200


async def test_wrong_passwords_of_a_manager_make_it_wait(
    client: httpx.AsyncClient, root: Headers, auth: Headers
) -> None:
    learner = await account(client, root, LEARNER_EMAIL)
    url = f"{API}/access/users/{learner['id']}/disable"
    bare = without_confirmation(root)
    for _ in range(5):
        await client.post(url, headers={**bare, "X-Confirm-Password": "guess"})
    waiting = await client.post(url, headers=root)
    assert waiting.status_code == 429 and waiting.json()["error"]["code"] == "too_many_attempts"


# --------------------------------------------------------- what is changed


async def test_a_role_change_lets_go_what_the_old_role_held(
    client: httpx.AsyncClient, root: Headers, auth: Headers
) -> None:
    learner = await account(client, root, LEARNER_EMAIL)
    base = f"{API}/access/users/{learner['id']}"
    assert (
        await client.put(f"{base}/role", headers=root, json={"role": "admin"})
    ).status_code == 200
    given = await client.put(
        f"{base}/permissions", headers=root, json={"permissions": ["help.edit", "accounts.manage"]}
    )
    assert given.json()["permissions"] == ["help.edit", "accounts.manage"]
    # A developer moderates nothing: help.edit goes, accounts.manage stays.
    moved = await client.put(f"{base}/role", headers=root, json={"role": "developer"})
    assert moved.json()["permissions"] == ["accounts.manage"]
    wrong = await client.put(
        f"{base}/permissions", headers=root, json={"permissions": ["help.edit"]}
    )
    assert wrong.status_code == 422 and wrong.json()["error"]["code"] == "permission_not_for_role"


async def test_a_switched_off_account_is_out_at_once_and_back_when_switched_on(
    client: httpx.AsyncClient, root: Headers, auth: Headers
) -> None:
    learner = await account(client, root, LEARNER_EMAIL)
    base = f"{API}/access/users/{learner['id']}"
    assert (await client.post(f"{base}/disable", headers=root)).json()["disabled"]
    out = await client.get(f"{API}/users/me", headers=auth)
    assert out.status_code == 403 and out.json()["error"]["code"] == "account_disabled"
    assert not (await client.post(f"{base}/enable", headers=root)).json()["disabled"]


async def test_a_new_password_is_asked_for_and_the_old_one_stops_working(
    client: httpx.AsyncClient, app: FastAPI, root: Headers, auth: Headers, mailer: MemoryMailer
) -> None:
    learner = await account(client, root, LEARNER_EMAIL)
    asked = await client.post(f"{API}/access/users/{learner['id']}/password-reset", headers=root)
    assert asked.status_code == 200, asked.text
    # Out at once: neither the session nor the access token it had still works.
    out = await client.get(f"{API}/users/me", headers=auth)
    assert out.status_code == 403 and out.json()["error"]["code"] == "password_reset_required"
    assert (await client.post(f"{API}/auth/refresh")).status_code == 401
    old = await client.post(
        f"{API}/auth/login", json={"email": LEARNER_EMAIL, "password": PASSWORD}
    )
    assert old.status_code == 401
    mail = mailer.last_to(LEARNER_EMAIL)
    assert "/reset-password?token=" in mail.text
    token = mail.text.split("token=")[1].split()[0]
    chosen = await client.post(
        f"{API}/auth/password-reset/confirm", json={"token": token, "password": "a brand new one"}
    )
    assert chosen.status_code == 204, chosen.text
    assert (
        await client.post(
            f"{API}/auth/login", json={"email": LEARNER_EMAIL, "password": "a brand new one"}
        )
    ).status_code == 200


async def test_only_the_accounts_of_admins_and_developers_are_removed(
    client: httpx.AsyncClient, app: FastAPI, root: Headers, auth: Headers
) -> None:
    learner = await account(client, root, LEARNER_EMAIL)
    kept = await client.delete(f"{API}/access/users/{learner['id']}", headers=root)
    assert kept.status_code == 409 and kept.json()["error"]["code"] == "not_removable"
    created = await client.post(
        f"{API}/access/users",
        headers=root,
        json={"email": "dev@example.com", "displayName": "Dev", "role": "developer"},
    )
    gone = await client.delete(f"{API}/access/users/{created.json()['id']}", headers=root)
    assert gone.status_code == 204
    database: Database = app.state.db
    async with database.session_factory() as session:
        assert await session.scalar(select(User).where(User.email == "dev@example.com")) is None
    # The journal still says whom it was about.
    [entry] = [e for e in await journal(client, root) if e["action"] == "account.deleted"]
    assert entry["targetEmail"] == "dev@example.com" and entry["details"]["id"]


# ------------------------------------------------------------------ who may


async def test_root_and_itself_are_out_of_reach(
    client: httpx.AsyncClient, app: FastAPI, root: Headers
) -> None:
    itself = await account(client, root, ROOT_EMAIL)
    refused = await client.post(f"{API}/access/users/{itself['id']}/disable", headers=root)
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "root_immutable"
    mila = await manager(app, client, root, "mila@example.com")
    own = await account(client, root, "mila@example.com")
    yourself = await client.post(f"{API}/access/users/{own['id']}/disable", headers=mila)
    assert yourself.status_code == 403 and yourself.json()["error"]["code"] == "not_yourself"


async def test_a_manager_root_let_manages_the_others_but_not_other_managers(
    client: httpx.AsyncClient, app: FastAPI, root: Headers, auth: Headers
) -> None:
    mila = await manager(app, client, root, "mila@example.com")
    learner = await account(client, mila, LEARNER_EMAIL)
    made = await client.put(
        f"{API}/access/users/{learner['id']}/role", headers=mila, json={"role": "admin"}
    )
    assert made.status_code == 200, made.text
    # Only root gives the right to manage: it would otherwise be handed on and on.
    handed = await client.put(
        f"{API}/access/users/{learner['id']}/permissions",
        headers=mila,
        json={"permissions": ["accounts.manage"]},
    )
    assert handed.status_code == 403 and handed.json()["error"]["code"] == "root_required"
    await manager(app, client, root, "oleg@example.com")
    oleg = await account(client, root, "oleg@example.com")
    other = await client.post(f"{API}/access/users/{oleg['id']}/disable", headers=mila)
    assert other.status_code == 403 and other.json()["error"]["code"] == "root_required"


async def test_without_the_permission_nobody_but_root_manages(
    client: httpx.AsyncClient, root: Headers, auth: Headers
) -> None:
    await set_role(client._transport.app.state.settings, LEARNER_EMAIL, "developer")  # type: ignore[attr-defined]
    for method, path in (("GET", "/access/users"), ("GET", "/access/audit")):
        refused = await client.request(method, f"{API}{path}", headers=auth)
        assert refused.status_code == 403 and refused.json()["error"]["code"] == "root_required"


# ------------------------------------------------------------------- the trail


async def test_each_change_is_in_the_journal_in_the_chat_and_told_to_the_owner(
    client: httpx.AsyncClient,
    root: Headers,
    auth: Headers,
    notifier: MemoryNotifier,
    mailer: MemoryMailer,
    app: FastAPI,
) -> None:
    learner = await account(client, root, LEARNER_EMAIL)
    told = len(notifier.sent)
    await client.put(
        f"{API}/access/users/{learner['id']}/role", headers=root, json={"role": "teacher"}
    )
    [entry] = await journal(client, root)
    assert entry["action"] == "account.role_changed"
    assert entry["actorEmail"] == ROOT_EMAIL and entry["targetEmail"] == LEARNER_EMAIL
    assert entry["details"] == {"before": "student", "after": "teacher"}
    assert len(notifier.sent) == told + 1 and LEARNER_EMAIL in notifier.sent[-1]
    assert "role" in mailer.last_to(LEARNER_EMAIL).subject.lower()
    database: Database = app.state.db
    async with database.session_factory() as session:
        assert await session.scalar(select(AuditEvent.ip)) is not None


async def test_the_journal_cannot_be_changed_through_the_application(
    client: httpx.AsyncClient, root: Headers
) -> None:
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        assert (
            await client.request(method, f"{API}/access/audit", headers=root)
        ).status_code == 405


async def test_the_journal_is_paged_newest_first(
    client: httpx.AsyncClient, root: Headers, auth: Headers
) -> None:
    learner = await account(client, root, LEARNER_EMAIL)
    for role in ("teacher", "student", "teacher"):
        await client.put(
            f"{API}/access/users/{learner['id']}/role", headers=root, json={"role": role}
        )
    first = (await client.get(f"{API}/access/audit", headers=root, params={"limit": 2})).json()
    assert [e["details"]["after"] for e in first["items"]] == ["teacher", "student"]
    rest = (
        await client.get(
            f"{API}/access/audit", headers=root, params={"limit": 2, "before": first["nextBefore"]}
        )
    ).json()
    assert [e["details"]["after"] for e in rest["items"]] == ["teacher"]
    assert rest["nextBefore"] is None


async def test_changes_from_the_server_are_in_the_journal_with_nobody_as_their_author(
    client: httpx.AsyncClient, root: Headers, auth: Headers, app: FastAPI
) -> None:
    await set_role(app.state.settings, LEARNER_EMAIL, "admin")
    [entry] = await journal(client, root)
    assert entry["action"] == "account.role_changed" and entry["actorEmail"] is None


async def test_the_registration_of_a_learner_still_signs_in_with_the_root_s_session(
    client: httpx.AsyncClient, app: FastAPI
) -> None:
    """The root fixture's password header is harmless elsewhere."""
    async with new_client(app) as browser:
        headers = await register(browser, "x@example.com")
        assert (
            await browser.get(
                f"{API}/users/me", headers={**headers, "X-Confirm-Password": ROOT_PASSWORD}
            )
        ).status_code == 200


async def test_the_first_manager_is_given_the_right_from_the_server(
    client: httpx.AsyncClient, app: FastAPI, root: Headers, auth: Headers
) -> None:
    from scripts.roles import grant

    await set_role(app.state.settings, LEARNER_EMAIL, "developer")
    line = await grant(app.state.settings, LEARNER_EMAIL, "accounts.manage")
    assert "accounts.manage" in line
    actions = [entry["action"] for entry in await journal(client, root)]
    assert actions == ["account.permissions_changed", "account.role_changed"]
    # A permission not made for the role is refused there too.
    with pytest.raises(Exception, match="not for the role"):
        await grant(app.state.settings, LEARNER_EMAIL, "help.edit")


async def test_one_confirmation_stands_for_a_few_changes_and_only_for_its_account(
    client: httpx.AsyncClient, app: FastAPI, root: Headers, auth: Headers
) -> None:
    bare = without_confirmation(root)
    wrong = await client.post(f"{API}/auth/confirm", headers=bare, json={"password": "not it"})
    assert wrong.status_code == 403
    confirmed = await client.post(
        f"{API}/auth/confirm", headers=bare, json={"password": ROOT_PASSWORD}
    )
    assert confirmed.status_code == 200 and confirmed.json()["expiresIn"] == 300
    token = confirmed.json()["token"]
    learner = await account(client, root, LEARNER_EMAIL)
    url = f"{API}/access/users/{learner['id']}/role"
    for role in ("teacher", "student"):
        done = await client.put(
            url, headers={**bare, "X-Confirm-Token": token}, json={"role": role}
        )
        assert done.status_code == 200, done.text
    # Somebody else's confirmation, or none that is real, is no confirmation.
    mila = await manager(app, client, root, "mila@example.com")
    refused = await client.put(
        url,
        headers={**without_confirmation(mila), "X-Confirm-Token": token},
        json={"role": "teacher"},
    )
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "password_required"
    forged = await client.put(
        url, headers={**bare, "X-Confirm-Token": "x.y.z"}, json={"role": "teacher"}
    )
    assert forged.status_code == 403


async def test_the_journal_forgets_what_is_older_than_a_year(
    client: httpx.AsyncClient, app: FastAPI, root: Headers, auth: Headers
) -> None:
    from datetime import timedelta

    from app.auth.cleanup import purge_once
    from app.core.db import utcnow

    database: Database = app.state.db
    async with database.session_factory() as session:
        session.add(AuditEvent(action="account.disabled", at=utcnow() - timedelta(days=400)))
        session.add(AuditEvent(action="account.enabled", at=utcnow() - timedelta(days=300)))
        await session.commit()
    await purge_once(database.session_factory, app.state.settings, app.state.mailer)
    assert [entry["action"] for entry in await journal(client, root)] == ["account.enabled"]
