"""The application's metrics: what Prometheus reads from `/metrics`.

Every metric is declared here, so that this file is the list of what an
installation can be watched by. Modules only record: `MAIL_SENT.labels("ok").inc()`.
Labels come from small fixed sets (a route's pattern, a kind, a result) and never
from data: no ids of users, courses or attempts, which would grow without bound.

**Several processes.** With more than one worker (`WEB_CONCURRENCY`), a scrape
reaches one of them at random. When `PROMETHEUS_MULTIPROC_DIR` names a directory,
every worker writes its numbers there and `/metrics` answers with the sum; the
directory must be empty when the container starts (it is a tmpfs in the image).
Without the variable there is one process and the default registry is enough.

A gauge that describes the process (connections in its pool) cannot be read at
scrape time in that mode, since the scrape sees one process only. Such gauges are
*sampled*: a sampler registered with `register_sampler` is run after every request
and before every scrape, and sets the gauge for the process it runs in.
"""

from __future__ import annotations

import atexit
import os
from collections.abc import Callable

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    REGISTRY,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
    multiprocess,
)

MULTIPROC_DIR_VARIABLE = "PROMETHEUS_MULTIPROC_DIR"

# ------------------------------------------------------------------------------ HTTP

HTTP_REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "route", "status"])
HTTP_LATENCY = Histogram(
    "http_request_duration_seconds", "HTTP request latency", ["method", "route"]
)
HTTP_IN_PROGRESS = Gauge(
    "easymusic_http_requests_in_progress",
    "Requests being served right now",
    multiprocess_mode="livesum",
)

# ----------------------------------------------------------------------- the process

BUILD_INFO = Gauge(
    "easymusic_build_info", "The release that is running", ["version"], multiprocess_mode="max"
)
DB_POOL = Gauge(
    "easymusic_db_pool_connections",
    "Connections of the database pool, by state",
    ["state"],
    multiprocess_mode="livesum",
)

# ------------------------------------------------------------------- the application

MAIL_SENT = Counter("easymusic_mail_sent_total", "Mails handed to the mail server", ["result"])
LOGINS = Counter("easymusic_auth_logins_total", "Sign-in attempts, by how they ended", ["result"])
REGISTRATIONS = Counter("easymusic_auth_registrations_total", "Accounts created", ["role"])
ACCOUNT_CHANGES = Counter(
    "easymusic_auth_account_changes_total",
    "Changes to accounts made by their managers (auth/management.py), by what was done",
    ["action"],
)
REGISTRATIONS_EXPIRED = Counter(
    "easymusic_auth_registrations_expired_total",
    "Registrations removed because their link was never opened",
)
GUESTS = Counter(
    "easymusic_auth_guests_total",
    "Guests (public lessons tried without an account): created, merged into an account at "
    "sign-in, not merged because the merge failed (the sign-in went on), removed after "
    "going unused",
    ["event"],
)
FEEDBACK = Counter(
    "easymusic_feedback_total", "Reports and suggestions sent through the application", ["kind"]
)
NOTIFICATIONS = Counter(
    "easymusic_notifications_total",
    "Messages to the chat of those who run the installation (Telegram), by how they went",
    ["result"],
)
ATTEMPTS_FINISHED = Counter(
    "easymusic_attempts_finished_total", "Practice and tests finished", ["kind", "passed"]
)
VALIDATION_SECONDS = Histogram(
    "easymusic_authoring_validation_seconds",
    "Time a draft spends being checked, waiting for a free slot included",
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30),
)
VALIDATIONS_WAITING = Gauge(
    "easymusic_authoring_validations_waiting",
    "Drafts waiting for a free slot to be checked",
    multiprocess_mode="livesum",
)
CONTENT_CACHE = Counter(
    "easymusic_content_cache_events_total", "Lookups in the cache of loaded content", ["event"]
)

if os.environ.get(MULTIPROC_DIR_VARIABLE):
    # A worker that stops takes its live gauges with it: otherwise the pool of a
    # worker that is gone would be counted for ever. (One that is killed outright
    # leaves its files until the container restarts with an empty directory.)
    atexit.register(lambda: multiprocess.mark_process_dead(os.getpid()))  # type: ignore[no-untyped-call]

# ------------------------------------------------------------------------- samplers

_samplers: list[Callable[[], None]] = []


def register_sampler(sampler: Callable[[], None]) -> Callable[[], None]:
    """Run `sampler` after every request and before every scrape. Returns how to stop it."""
    _samplers.append(sampler)

    def unregister() -> None:
        if sampler in _samplers:
            _samplers.remove(sampler)

    return unregister


def sample() -> None:
    for sampler in list(_samplers):
        sampler()


# ---------------------------------------------------------------------------- output


def exposition() -> tuple[bytes, str]:
    """The metrics in Prometheus' text format, summed over the workers if there are several."""
    sample()
    if os.environ.get(MULTIPROC_DIR_VARIABLE):
        registry = CollectorRegistry()
        multiprocess.MultiProcessCollector(registry)  # type: ignore[no-untyped-call]
        return generate_latest(registry), CONTENT_TYPE_LATEST
    return generate_latest(REGISTRY), CONTENT_TYPE_LATEST
