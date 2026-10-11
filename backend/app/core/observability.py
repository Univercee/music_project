"""Structured JSON logs, request ids and Prometheus metrics."""

from __future__ import annotations

import json
import logging
import time
import uuid
from contextvars import ContextVar

from fastapi import FastAPI, Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.core import error_reporting, metrics

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

logger = logging.getLogger("app.http")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "request_id": request_id_var.get(),
        }
        entry.update(getattr(record, "fields", {}))
        if record.exc_info:
            entry["exc"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level.upper())
    # Uvicorn's own access log would duplicate ours.
    logging.getLogger("uvicorn.access").disabled = True


def note_user(request: Request, user_id: uuid.UUID, role: str) -> None:
    """Remember whose request this is, for its log line and for a report of its failure.
    Called once the account is known."""
    request.state.user_id = str(user_id)
    error_reporting.note_user(user_id, role)


def _route_template(request: Request) -> str:
    """The route pattern, not the concrete path, to keep metric label cardinality bounded.

    Read from what the router left in the scope once it had matched: that is the
    endpoint's own route, however deep the routers it was included through.
    """
    route = request.scope.get("route")
    pattern = getattr(route, "path_format", None) or getattr(route, "path", None)
    if not isinstance(pattern, str):
        return "unmatched"
    # A router included under a prefix knows only its own part of the pattern. The
    # rest is literal, so it is taken from the path: whatever the pattern does not cover.
    path = request.url.path.strip("/").split("/")
    extra = len(path) - len(pattern.strip("/").split("/"))
    return f"/{'/'.join(path[:extra])}{pattern}" if extra > 0 else pattern


class ObservabilityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        token = request_id_var.set(request_id)
        error_reporting.note_request(request_id)
        started = time.perf_counter()
        status = 500
        metrics.HTTP_IN_PROGRESS.inc()
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            elapsed = time.perf_counter() - started
            route = _route_template(request)
            metrics.HTTP_IN_PROGRESS.dec()
            metrics.HTTP_REQUESTS.labels(request.method, route, str(status)).inc()
            metrics.HTTP_LATENCY.labels(request.method, route).observe(elapsed)
            metrics.sample()
            logger.info(
                "request",
                extra={
                    "fields": {
                        "method": request.method,
                        # The path without its query: a query may carry what was typed.
                        "path": request.url.path,
                        "route": route,
                        "status": status,
                        # The account by id, never by e-mail; None for a visitor.
                        "user_id": getattr(request.state, "user_id", None),
                        "duration_ms": round(elapsed * 1000, 1),
                    }
                },
            )
            request_id_var.reset(token)


def install_observability(app: FastAPI) -> None:
    app.add_middleware(ObservabilityMiddleware)

    @app.get("/metrics", include_in_schema=False)
    async def read_metrics() -> Response:
        body, content_type = metrics.exposition()
        return Response(body, media_type=content_type)
