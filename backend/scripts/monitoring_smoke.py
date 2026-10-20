"""Check that a running stack is really being watched (docs/monitoring.md).

    python backend/scripts/monitoring_smoke.py

It makes a request to the application and then looks for it everywhere it should
have left a trace: in the metrics Prometheus scraped, in the logs Loki received
from both the gateway and the backend, on the dashboards. It also checks that every
target answers, that the alert rules are loaded and that Alertmanager is up.

Addresses are those of a stack started on this machine; override with
SMOKE_APP_URL, SMOKE_PROMETHEUS_URL, SMOKE_GRAFANA_URL, SMOKE_ALERTMANAGER_URL,
and GRAFANA_ADMIN_USER / GRAFANA_ADMIN_PASSWORD.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

APP = os.environ.get("SMOKE_APP_URL", "http://localhost:8080")
PROMETHEUS = os.environ.get("SMOKE_PROMETHEUS_URL", "http://localhost:9090")
GRAFANA = os.environ.get("SMOKE_GRAFANA_URL", "http://localhost:3000")
ALERTMANAGER = os.environ.get("SMOKE_ALERTMANAGER_URL", "http://localhost:9093")
GRAFANA_AUTH = base64.b64encode(
    f"{os.environ.get('GRAFANA_ADMIN_USER', 'admin')}:"
    f"{os.environ.get('GRAFANA_ADMIN_PASSWORD', 'admin')}".encode()
).decode()

# What must answer in every installation; the host's exporters are optional.
JOBS = ("backend", "postgres", "gateway", "prometheus", "alertmanager", "loki", "alloy")
DASHBOARDS = ("easymusic-application", "easymusic-infrastructure", "easymusic-logs")
WAIT_SECONDS = 90


def fetch(url: str, *, headers: dict[str, str] | None = None) -> tuple[int, dict[str, str], bytes]:
    request = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers), error.read()


def get_json(url: str, *, grafana: bool = False) -> Any:
    headers = {"Authorization": f"Basic {GRAFANA_AUTH}"} if grafana else None
    status, _, body = fetch(url, headers=headers)
    if status != 200:
        raise RuntimeError(f"{url} answered {status}: {body[:200]!r}")
    return json.loads(body)


def eventually(check: Callable[[], str | None]) -> str | None:
    """Run `check` until it has nothing to complain about, or time runs out."""
    deadline = time.monotonic() + WAIT_SECONDS
    while True:
        try:
            problem = check()
        except (OSError, RuntimeError, ValueError) as error:
            problem = str(error)
        if problem is None or time.monotonic() > deadline:
            return problem
        time.sleep(3)


def prometheus_query(expression: str) -> list[Any]:
    query = urllib.parse.urlencode({"query": expression})
    result: list[Any] = get_json(f"{PROMETHEUS}/api/v1/query?{query}")["data"]["result"]
    return result


def loki_lines(selector: str) -> int:
    """How many lines of the last ten minutes match, asked through Grafana (Loki has no port)."""
    now = time.time_ns()
    query = urllib.parse.urlencode(
        {"query": selector, "start": now - 600 * 10**9, "end": now, "limit": 20}
    )
    url = f"{GRAFANA}/api/datasources/proxy/uid/loki/loki/api/v1/query_range?{query}"
    streams = get_json(url, grafana=True)["data"]["result"]
    return sum(len(stream["values"]) for stream in streams)


def main() -> int:
    failures: list[str] = []

    def step(name: str, check: Callable[[], str | None]) -> None:
        problem = eventually(check)
        print(
            f"{'ok  ' if problem is None else 'FAIL'}  {name}" + (f": {problem}" if problem else "")
        )
        if problem:
            failures.append(name)

    # A request to follow through everything.
    status, headers, _ = fetch(f"{APP}/api/v1/healthz")
    request_id = {key.lower(): value for key, value in headers.items()}.get("x-request-id", "")
    if status != 200 or not request_id:
        print(f"FAIL  the application does not answer at {APP} (status {status})")
        return 1
    print(f"ok    the application answers; following request {request_id}")

    def metrics_are_private() -> str | None:
        _, _, body = fetch(f"{APP}/metrics")
        return (
            "the gateway serves /metrics to the outside" if b"http_requests_total" in body else None
        )

    def targets() -> str | None:
        active = get_json(f"{PROMETHEUS}/api/v1/targets")["data"]["activeTargets"]
        up = {target["labels"]["job"] for target in active if target["health"] == "up"}
        down = [f"{t['labels']['job']} ({t['lastError']})" for t in active if t["health"] != "up"]
        missing = sorted(set(JOBS) - up)
        # The exporters of the host are there only with `--profile host`.
        down = [entry for entry in down if not entry.startswith(("containers", "host"))]
        return f"not up: {missing + down}" if missing or down else None

    def rules() -> str | None:
        groups = get_json(f"{PROMETHEUS}/api/v1/rules")["data"]["groups"]
        names = {rule["name"] for group in groups for rule in group["rules"]}
        wanted = {"AllBackendsDown", "HighErrorRate", "MailFailing", "DiskSpaceLow"}
        return None if wanted <= names else f"rules not loaded: {sorted(wanted - names)}"

    def scraped() -> str | None:
        seen = prometheus_query('sum(http_requests_total{job="backend",route="/api/v1/healthz"})')
        return None if seen and float(seen[0]["value"][1]) > 0 else "no requests counted yet"

    def exporters() -> str | None:
        for expression in ("pg_up == 1", "nginx_up == 1", "easymusic_build_info"):
            if not prometheus_query(expression):
                return f"{expression} has no data"
        return None

    def grafana() -> str | None:
        found = {
            board["uid"] for board in get_json(f"{GRAFANA}/api/search?type=dash-db", grafana=True)
        }
        if not set(DASHBOARDS) <= found:
            return f"dashboards missing: {sorted(set(DASHBOARDS) - found)}"
        for uid in ("prometheus", "loki"):
            health = get_json(f"{GRAFANA}/api/datasources/uid/{uid}/health", grafana=True)
            if health.get("status") != "OK":
                return f"data source {uid}: {health.get('message')}"
        return None

    def logged(service: str) -> Callable[[], str | None]:
        def check() -> str | None:
            found = loki_lines(f'{{service="{service}"}} |= "{request_id}"')
            return None if found else f"no line of {service} with the request id in Loki"

        return check

    def alertmanager() -> str | None:
        status = get_json(f"{ALERTMANAGER}/api/v2/status")
        return None if status["cluster"]["status"] in {"ready", "disabled"} else "not ready"

    step("metrics are not served to the outside", metrics_are_private)
    step("every target answers Prometheus", targets)
    step("the alert rules are loaded", rules)
    step("the request was counted", scraped)
    step("PostgreSQL, the gateway and the release report", exporters)
    step("Grafana has its dashboards and reaches both sources", grafana)
    step("the backend's line of the request is in Loki", logged("backend"))
    step("the gateway's line of the request is in Loki", logged("gateway"))
    step("Alertmanager is up", alertmanager)

    print()
    print("monitoring works" if not failures else f"{len(failures)} check(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
