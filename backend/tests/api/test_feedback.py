"""What people tell the team: written by anybody, copied to the team's chat, read by
admins and root in the inbox (app/feedback)."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.core.notify import MemoryNotifier
from scripts.roles import set_role
from tests.conftest import (
    LEARNER_EMAIL,
    ROOT_EMAIL,
    ROOT_PASSWORD,
    confirm,
    new_client,
    register,
    sign_in,
)

pytestmark = pytest.mark.db

API = "/api/v1"
Headers = dict[str, str]
REPORT = {"kind": "bug", "message": "The piano does not sound on my phone.", "page": "/lesson/x"}


@pytest.fixture
def chat(app: FastAPI) -> MemoryNotifier:
    """The team's chat, emptied for the test; it answers unless told otherwise."""
    notifier: MemoryNotifier = app.state.notifier
    notifier.sent.clear()
    notifier.failing = False
    return notifier


async def root_of(app: FastAPI) -> Headers:
    async with new_client(app) as browser:
        await confirm(browser, app, ROOT_EMAIL)
        return await sign_in(browser, ROOT_EMAIL, ROOT_PASSWORD)


async def inbox(client: httpx.AsyncClient, headers: Headers, state: str = "open") -> Any:
    response = await client.get(f"{API}/feedback/inbox", headers=headers, params={"state": state})
    assert response.status_code == 200, response.text
    return response.json()


async def test_a_visitor_writes_and_the_team_is_told(
    app: FastAPI, client: httpx.AsyncClient, chat: MemoryNotifier
) -> None:
    sent = await client.post(f"{API}/feedback", json={**REPORT, "contact": "Visitor@Example.com"})
    assert sent.status_code == 201, sent.text
    [text] = chat.sent
    assert text.startswith("🐞 An error · ")
    assert "The piano does not sound on my phone." in text
    assert "Page: /lesson/x" in text
    assert "a visitor without an account, answer at visitor@example.com" in text
    assert "/feedback/inbox" in text

    [item] = (await inbox(client, await root_of(app)))["items"]
    assert item["author"] is None and item["role"] is None
    assert item["contact"] == "visitor@example.com"
    assert item["notified"] is True


async def test_an_account_is_answered_at_its_own_address(
    app: FastAPI, client: httpx.AsyncClient, chat: MemoryNotifier
) -> None:
    headers = await register(client)
    sent = await client.post(
        f"{API}/feedback",
        headers=headers,
        json={
            "kind": "idea",
            "message": "  More dictations, please.  ",
            "contact": "x@example.com",
        },
    )
    assert sent.status_code == 201, sent.text
    assert f"Anna <{LEARNER_EMAIL}> (student)" in chat.sent[-1]
    assert chat.sent[-1].startswith("💡 An idea")

    [item] = (await inbox(client, await root_of(app)))["items"]
    assert item["message"] == "More dictations, please."
    assert item["author"]["email"] == LEARNER_EMAIL and item["role"] == "student"
    # An account's own address is the one to answer at: another is not kept.
    assert item["contact"] == ""


async def test_what_a_guest_wrote_becomes_the_account_s(
    app: FastAPI, client: httpx.AsyncClient, chat: MemoryNotifier
) -> None:
    guest = (await client.post(f"{API}/auth/guest", json={"locale": "en"})).json()
    headers = {"Authorization": f"Bearer {guest['accessToken']}"}
    await client.post(f"{API}/feedback", headers=headers, json=REPORT)
    assert "a guest" in chat.sent[-1]
    # The same browser registers: what the guest wrote is the account's now.
    await register(client)
    [item] = (await inbox(client, await root_of(app)))["items"]
    assert item["author"]["email"] == LEARNER_EMAIL


@pytest.mark.parametrize(
    "body",
    [
        {**REPORT, "message": "  a "},
        {**REPORT, "message": "x" * 4001},
        {**REPORT, "kind": "praise"},
        {**REPORT, "contact": "not an address"},
        {**REPORT, "page": "/" * 501},
    ],
)
async def test_a_message_says_something_of_a_known_kind(
    client: httpx.AsyncClient, chat: MemoryNotifier, body: dict[str, Any]
) -> None:
    response = await client.post(f"{API}/feedback", json=body)
    assert response.status_code == 422, response.text
    assert chat.sent == []


async def test_a_chat_that_is_away_loses_nothing(
    app: FastAPI, client: httpx.AsyncClient, chat: MemoryNotifier
) -> None:
    chat.failing = True
    sent = await client.post(f"{API}/feedback", json=REPORT)
    assert sent.status_code == 201, sent.text
    [item] = (await inbox(client, await root_of(app)))["items"]
    assert item["notified"] is False


async def test_the_inbox_is_for_admins_and_root(
    app: FastAPI, client: httpx.AsyncClient, chat: MemoryNotifier
) -> None:
    await client.post(f"{API}/feedback", json=REPORT)
    await client.post(f"{API}/feedback", json={**REPORT, "kind": "other", "message": "Hello there"})

    assert (await client.get(f"{API}/feedback/inbox")).status_code == 401
    async with new_client(app) as browser:
        student = await register(browser)
        refused = await browser.get(f"{API}/feedback/inbox", headers=student)
        assert refused.status_code == 403
        assert refused.json()["error"]["code"] == "admin_required"
        # An admin is made on the server, not through the application.
        await set_role(app.state.settings, LEARNER_EMAIL, "admin")
        page = await inbox(browser, student)
    assert [item["message"] for item in page["items"]] == ["Hello there", REPORT["message"]]
    assert page["open"] == 2


async def test_a_message_is_marked_handled_and_opened_again(
    app: FastAPI, client: httpx.AsyncClient, chat: MemoryNotifier
) -> None:
    await client.post(f"{API}/feedback", json=REPORT)
    root = await root_of(app)
    [item] = (await inbox(client, root))["items"]

    marked = await client.patch(
        f"{API}/feedback/inbox/{item['id']}", headers=root, json={"handled": True}
    )
    assert marked.status_code == 200, marked.text
    assert marked.json()["handledAt"] is not None
    assert (await inbox(client, root))["items"] == []
    assert (await inbox(client, root))["open"] == 0
    assert [entry["id"] for entry in (await inbox(client, root, "handled"))["items"]] == [
        item["id"]
    ]

    await client.patch(f"{API}/feedback/inbox/{item['id']}", headers=root, json={"handled": False})
    assert [entry["id"] for entry in (await inbox(client, root))["items"]] == [item["id"]]
    missing = await client.patch(
        f"{API}/feedback/inbox/00000000-0000-0000-0000-000000000000",
        headers=root,
        json={"handled": True},
    )
    assert missing.status_code == 404
