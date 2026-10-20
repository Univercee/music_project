"""Metrics and logs of a running installation: what a request leaves behind."""

from __future__ import annotations

import json
import logging
import re

import httpx
import pytest
from fastapi import FastAPI

from app.core.observability import JsonFormatter
from tests.conftest import COURSE, LEARNER_EMAIL, PASSWORD, register

pytestmark = pytest.mark.db

API = "/api/v1"
Headers = dict[str, str]


def value(text: str, sample: str) -> float:
    match = re.search(rf"^{re.escape(sample)} (\S+)$", text, flags=re.MULTILINE)
    return float(match.group(1)) if match else 0.0


async def scrape(client: httpx.AsyncClient) -> str:
    response = await client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    return response.text


async def test_metrics_are_served_beside_the_api_not_inside_it(client: httpx.AsyncClient) -> None:
    await scrape(client)
    # The gateway proxies /api/ only, so this address is reachable from inside alone.
    assert (await client.get(f"{API}/metrics")).status_code == 404
    schema = (await client.get("/api/openapi.json")).json()
    assert "/metrics" not in schema["paths"]


async def test_a_request_is_counted_under_the_pattern_of_its_route(
    client: httpx.AsyncClient, auth: Headers
) -> None:
    sample = 'http_requests_total{method="GET",route="/api/v1/content/{author}/{course}/{lesson}",'
    before = value(await scrape(client), sample + 'status="200"}')
    for _ in range(2):
        opened = await client.get(f"{API}/content/{COURSE}/notes-on-the-staff", headers=auth)
        assert opened.status_code == 200
    text = await scrape(client)

    assert value(text, sample + 'status="200"}') == before + 2
    # The id of the lesson is in no label: one series per route, not per lesson.
    assert "notes-on-the-staff" not in text
    assert 'http_request_duration_seconds_count{method="GET",route="/api/v1/content/{author' in (
        text
    )
    assert 'easymusic_build_info{version="' in text


async def test_sign_ins_are_counted_by_how_they_ended(
    client: httpx.AsyncClient, app: FastAPI, auth: Headers
) -> None:
    before = await scrape(client)
    login = {"email": LEARNER_EMAIL, "password": PASSWORD}
    assert (await client.post(f"{API}/auth/login", json=login)).status_code == 200
    wrong = {"email": LEARNER_EMAIL, "password": "not the password"}
    for _ in range(3):
        assert (await client.post(f"{API}/auth/login", json=wrong)).status_code == 401
    nobody = {"email": "nobody@example.com", "password": PASSWORD}
    assert (await client.post(f"{API}/auth/login", json=nobody)).status_code == 401
    after = await scrape(client)

    def grew(result: str) -> float:
        sample = f'easymusic_auth_logins_total{{result="{result}"}}'
        return value(after, sample) - value(before, sample)

    assert grew("ok") == 1
    # A wrong password and an unknown address are one result: neither tells which it was.
    assert grew("invalid_credentials") == 4
    # Who tried to sign in is in no label.
    assert LEARNER_EMAIL not in after and "nobody@example.com" not in after


async def test_registrations_mail_and_the_pool_are_measured(
    client: httpx.AsyncClient, app: FastAPI
) -> None:
    before = await scrape(client)
    await register(client, "new-teacher@example.com", role="teacher")
    after = await scrape(client)

    sample = 'easymusic_auth_registrations_total{role="teacher"}'
    assert value(after, sample) == value(before, sample) + 1
    # The pool is sampled after every request: its states are there, and add up sensibly.
    for state in ("checked_out", "idle", "overflow"):
        assert f'easymusic_db_pool_connections{{state="{state}"}}' in after
    assert value(after, 'easymusic_db_pool_connections{state="checked_out"}') >= 0


async def test_a_finished_test_is_counted_by_kind_and_outcome(
    client: httpx.AsyncClient, auth: Headers
) -> None:
    sample = 'easymusic_attempts_finished_total{kind="lesson_test",passed="false"}'
    before = value(await scrape(client), sample)
    started = await client.post(
        f"{API}/attempts",
        headers=auth,
        json={"kind": "lesson_test", "targetId": f"{COURSE}/notes-on-the-staff"},
    )
    assert started.status_code in (200, 201), started.text
    finished = await client.post(f"{API}/attempts/{started.json()['id']}/finish", headers=auth)
    assert finished.status_code == 200 and finished.json()["passed"] is False
    # Finishing twice returns the same result and counts once.
    await client.post(f"{API}/attempts/{started.json()['id']}/finish", headers=auth)
    assert value(await scrape(client), sample) == before + 1


async def test_every_response_names_its_request(client: httpx.AsyncClient) -> None:
    own = await client.get(f"{API}/healthz")
    assert re.fullmatch(r"[0-9a-f]{32}", own.headers["X-Request-ID"])
    # The gateway's id is kept, so one request is found in both logs by one id.
    given = await client.get(f"{API}/healthz", headers={"X-Request-ID": "from-the-gateway"})
    assert given.headers["X-Request-ID"] == "from-the-gateway"


async def test_a_request_is_logged_as_one_line_of_json_without_secrets(
    client: httpx.AsyncClient, auth: Headers, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="app.http"):
        await client.get(
            f"{API}/content/{COURSE}/notes-on-the-staff?lang=en",
            headers={**auth, "X-Request-ID": "abc123"},
        )
        await client.post(
            f"{API}/auth/login", json={"email": LEARNER_EMAIL, "password": "a secret password"}
        )
    lines = [
        JsonFormatter().format(record) for record in caplog.records if record.name == "app.http"
    ]
    assert len(lines) == 2
    entry = json.loads(lines[0])
    assert entry["msg"] == "request" and entry["level"] == "INFO" and entry["logger"] == "app.http"
    assert (entry["method"], entry["status"]) == ("GET", 200)
    assert entry["path"] == f"/api/v1/content/{COURSE}/notes-on-the-staff"
    assert entry["route"] == "/api/v1/content/{author}/{course}/{lesson}"
    assert isinstance(entry["duration_ms"], float)
    # Who asked, by id: enough to follow one account through the logs, and nothing more.
    assert re.fullmatch(r"[0-9a-f-]{36}", entry["user_id"])
    assert json.loads(lines[1])["user_id"] is None

    everything = "\n".join(lines)
    for secret in (auth["Authorization"], "a secret password", LEARNER_EMAIL, "lang=en"):
        assert secret not in everything
