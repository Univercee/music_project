"""Reporting of the application's own failures to an error tracker.

A failure here is an exception nobody handled, or an answer with a 5xx status:
something the code did not expect. What the application refuses on purpose (a
wrong password, a page that is not the asker's, a draft that does not validate) is
an `AppError`, is answered with a 4xx status, and is not reported.

The tracker is GlitchTip (docs/monitoring.md), spoken to with Sentry's SDK; this
module is the only one that knows the SDK. Without `FML_ERROR_REPORTING_DSN`
nothing is installed and nothing is sent.

What a report carries: the exception with its stack, the route, the request id
(the same one the logs carry), and the account by id and role. What it never
carries: the `Authorization` header, cookies, bodies and query strings of
requests, e-mail addresses, values of local variables.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

import sentry_sdk
from sentry_sdk.transport import Transport
from sentry_sdk.types import Event, Hint

from app.core.config import Settings
from app.core.errors import AppError

logger = logging.getLogger(__name__)

# Whatever a request may carry that identifies a person or lets one act as them.
_REQUEST_FIELDS_DROPPED = ("cookies", "data", "query_string", "env")
_HEADERS_DROPPED = frozenset({"authorization", "cookie", "set-cookie", "x-forwarded-for"})
_REDACTED = "[removed]"


def scrub(event: Event, hint: Hint) -> Event | None:
    """Last look at a report before it leaves: drop what is expected, strip what is private."""
    raised = hint.get("exc_info", (None, None, None))[1]
    if isinstance(raised, AppError) and raised.status_code < 500:
        return None

    request: dict[str, Any] | None = event.get("request")
    if request:
        for field in _REQUEST_FIELDS_DROPPED:
            request.pop(field, None)
        headers = request.get("headers")
        if isinstance(headers, dict):
            for name in list(headers):
                if name.lower() in _HEADERS_DROPPED:
                    headers[name] = _REDACTED
        url = request.get("url")
        if isinstance(url, str):
            request["url"] = url.split("?", 1)[0]

    # The account, by what the application itself logs: an id and a role. Never an
    # address the SDK may have picked up on its own.
    user: dict[str, Any] | None = event.get("user")
    if user:
        event["user"] = {key: user[key] for key in ("id", "role") if key in user}
    return event


def configure_error_reporting(
    settings: Settings, *, release: str, transport: type[Transport] | None = None
) -> bool:
    """Start reporting if the installation names a tracker. Returns whether it did.

    `transport` replaces the network in tests.
    """
    if not settings.error_reporting_dsn:
        return False
    sentry_sdk.init(
        dsn=settings.error_reporting_dsn,
        environment=settings.environment,
        release=release,
        transport=transport,
        before_send=scrub,
        # Errors only: no performance traces, no profiles.
        traces_sample_rate=0.0,
        send_default_pii=False,
        max_request_body_size="never",
        include_local_variables=False,
        # A line of the log at ERROR is a report too (and carries the logger's name).
        attach_stacktrace=False,
    )
    logger.info("error reporting is on")
    return True


def note_request(request_id: str) -> None:
    """Tie whatever is reported during this request to its line in the logs."""
    sentry_sdk.set_tag("request_id", request_id)


def note_user(user_id: uuid.UUID, role: str) -> None:
    """Whose request this is: enough to see who is affected, not who they are."""
    sentry_sdk.set_user({"id": str(user_id), "role": role})
