"""Reports of the application's failures: what is sent, what is not, what never leaves."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
import sentry_sdk
from fastapi import FastAPI, Request
from sentry_sdk.envelope import Envelope
from sentry_sdk.transport import Transport

from app.core.config import Settings
from app.core.error_reporting import configure_error_reporting, scrub
from app.core.errors import ConflictError, NotFoundError, install_error_handlers
from app.core.observability import install_observability, note_user

DSN = "http://public@errors.invalid/1"
USER_ID = uuid.UUID("11111111-2222-4333-8444-555555555555")


class Recorder(Transport):
    """Keeps what would have been sent."""

    events: list[dict[str, Any]] = []  # noqa: RUF012 - one list for the test, reset by the fixture

    def capture_envelope(self, envelope: Envelope) -> None:
        event = envelope.get_event()
        if event is not None:
            Recorder.events.append(dict(event))


@pytest.fixture
def reports() -> Iterator[list[dict[str, Any]]]:
    Recorder.events = []
    settings = Settings(error_reporting_dsn=DSN, environment="test")
    assert configure_error_reporting(settings, release="1.2.3", transport=Recorder) is True
    try:
        yield Recorder.events
    finally:
        sentry_sdk.get_client().close()
        sentry_sdk.init()  # back to reporting nothing


def application() -> FastAPI:
    app = FastAPI()
    install_error_handlers(app)
    install_observability(app)

    @app.get("/lessons/{lesson_id}")
    async def lesson(lesson_id: str, request: Request) -> dict[str, str]:
        note_user(request, USER_ID, "teacher")
        if lesson_id == "missing":
            raise NotFoundError("no such lesson", code="lesson_not_found")
        if lesson_id == "taken":
            raise ConflictError("already there", code="conflict")
        secret = "a value of a local variable"
        raise RuntimeError(f"the lesson {lesson_id} broke ({len(secret)})")

    return app


async def ask(path: str, **kwargs: Any) -> httpx.Response:
    transport = httpx.ASGITransport(app=application(), raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.get(path, **kwargs)


def test_nothing_is_installed_without_an_address() -> None:
    assert configure_error_reporting(Settings(error_reporting_dsn=""), release="1") is False
    assert not sentry_sdk.get_client().is_active()


async def test_an_exception_nobody_handled_is_reported(reports: list[dict[str, Any]]) -> None:
    response = await ask(
        "/lessons/broken?token=in-the-query",
        headers={
            "Authorization": "Bearer the-access-token",
            "Cookie": "refresh=the-refresh-token",
            "X-Request-ID": "abc123",
        },
    )
    assert response.status_code == 500
    sentry_sdk.flush()
    assert len(reports) == 1
    report = reports[0]

    error = report["exception"]["values"][-1]
    assert (error["type"], error["value"]) == ("RuntimeError", "the lesson broken broke (27)")
    assert (report["release"], report["environment"]) == ("1.2.3", "test")
    # Found in the logs by the same id, and seen under the pattern of its route.
    assert report["tags"]["request_id"] == "abc123"
    assert report["transaction"] == "/lessons/{lesson_id}"
    # Who was affected: an id and a role, nothing that says who they are.
    assert report["user"] == {"id": str(USER_ID), "role": "teacher"}


async def test_a_report_carries_nothing_that_lets_one_act_as_the_account(
    reports: list[dict[str, Any]],
) -> None:
    await ask(
        "/lessons/broken?token=in-the-query",
        headers={"Authorization": "Bearer the-access-token", "Cookie": "refresh=the-refresh-token"},
    )
    sentry_sdk.flush()
    everything = repr(reports[0])
    for secret in ("the-access-token", "the-refresh-token", "in-the-query"):
        assert secret not in everything
    # Values of local variables stay on the server too: frames carry code, not data.
    frames = reports[0]["exception"]["values"][-1]["stacktrace"]["frames"]
    assert frames and all("vars" not in frame for frame in frames)
    request = reports[0]["request"]
    assert request["url"] == "http://testserver/lessons/broken"
    assert "cookies" not in request and "data" not in request and "query_string" not in request


@pytest.mark.parametrize(("lesson", "status"), [("missing", 404), ("taken", 409)])
async def test_what_the_application_refuses_on_purpose_is_not_a_failure(
    reports: list[dict[str, Any]], lesson: str, status: int
) -> None:
    assert (await ask(f"/lessons/{lesson}")).status_code == status
    sentry_sdk.flush()
    assert reports == []


def test_scrubbing_drops_expected_errors_and_strips_private_fields() -> None:
    refused = NotFoundError("no such lesson")
    assert scrub({}, {"exc_info": (NotFoundError, refused, None)}) is None

    event: dict[str, Any] = {
        "request": {
            "url": "https://learn.example.com/api/v1/x?email=anna@example.com",
            "headers": {"Authorization": "Bearer t", "COOKIE": "c=1", "Accept": "*/*"},
            "cookies": {"refresh": "t"},
            "data": {"password": "p"},
            "query_string": "email=anna@example.com",
        },
        "user": {
            "id": "u1",
            "role": "student",
            "email": "anna@example.com",
            "ip_address": "1.2.3.4",
        },
    }
    cleaned = scrub(event, {"exc_info": (RuntimeError, RuntimeError("x"), None)})  # type: ignore[arg-type]
    assert cleaned is not None
    assert cleaned["request"] == {
        "url": "https://learn.example.com/api/v1/x",
        "headers": {"Authorization": "[removed]", "COOKIE": "[removed]", "Accept": "*/*"},
    }
    assert cleaned["user"] == {"id": "u1", "role": "student"}
    # An event with neither a request nor a user (a log line, say) passes as it is.
    assert scrub({"message": "x"}, {}) == {"message": "x"}  # type: ignore[typeddict-item,typeddict-unknown-key]
