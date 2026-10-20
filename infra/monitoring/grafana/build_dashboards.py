"""Writes Grafana's provisioning and the dashboards (dashboards/*.json).

The dashboards are generated, so that panels of one kind look and behave alike and a
change of a query is a change of one line here:

    python infra/monitoring/grafana/build_dashboards.py          # write the files
    python infra/monitoring/grafana/build_dashboards.py --check  # fail if they are stale

Grafana reads the JSON files; this script is not needed to run the stack. A test
(backend/tests/test_monitoring.py) checks that the files are what it writes.
"""

import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
CHECK = "--check" in sys.argv
stale: list[str] = []
PROM = {"type": "prometheus", "uid": "prometheus"}
LOKI = {"type": "loki", "uid": "loki"}
RATE = "$__rate_interval"


def write(rel: str, text: str) -> None:
    path = root / rel
    if CHECK:
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            stale.append(rel)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


write("provisioning/datasources/datasources.yml", """# The two sources every dashboard reads. Their uids are what the dashboards refer to.
apiVersion: 1

datasources:
  - name: Prometheus
    uid: prometheus
    type: prometheus
    access: proxy
    url: http://prometheus:9090
    isDefault: true
    editable: false
    jsonData:
      # The longest time between two scrapes (prometheus.yml): rates on the dashboards
      # are taken over four of these, so that they always have points to work with.
      timeInterval: 1m

  - name: Loki
    uid: loki
    type: loki
    access: proxy
    url: http://loki:3100
    editable: false
    jsonData:
      maxLines: 1000
      # A request id in a line of the backend's or the gateway's log leads to every
      # line of that request, in both.
      derivedFields:
        - name: request
          matcherRegex: '"request_id": ?"([0-9a-f]{32})"'
          url: '{service=~"backend|gateway"} |= "$${__value.raw}"'
          datasourceUid: loki
          urlDisplayLabel: The whole request
""")
write("provisioning/dashboards/dashboards.yml", """# Dashboards are files of the repository: changed by a commit, not in the browser.
apiVersion: 1

providers:
  - name: easymusic
    folder: EasyMusic
    type: file
    disableDeletion: true
    allowUiUpdates: false
    updateIntervalSeconds: 30
    options:
      path: /var/lib/grafana/dashboards
""")


class Board:
    def __init__(self, uid: str, title: str, description: str, tags: list[str]) -> None:
        self.data = {
            "uid": uid,
            "title": title,
            "description": description,
            "tags": ["easymusic", *tags],
            "schemaVersion": 41,
            "version": 1,
            "editable": False,
            "graphTooltip": 1,
            "refresh": "30s",
            "time": {"from": "now-3h", "to": "now"},
            "timezone": "browser",
            "templating": {"list": []},
            "annotations": {"list": []},
            "links": [
                {"title": other, "type": "link", "url": f"/d/{other_uid}", "keepTime": True, "icon": "dashboard"}
                for other_uid, other in (("easymusic-application", "Application"), ("easymusic-infrastructure", "Infrastructure"), ("easymusic-logs", "Logs"))
                if other_uid != uid
            ],
            "panels": [],
        }
        self._id = 0
        self._x = 0
        self._y = 0
        self._row_height = 0

    def _place(self, width: int, height: int) -> dict:
        if self._x + width > 24:
            self._x = 0
            self._y += self._row_height
            self._row_height = 0
        position = {"x": self._x, "y": self._y, "w": width, "h": height}
        self._x += width
        self._row_height = max(self._row_height, height)
        return position

    def row(self, title: str) -> None:
        self._x = 0
        self._y += self._row_height
        self._row_height = 0
        self._id += 1
        self.data["panels"].append({"id": self._id, "type": "row", "title": title, "collapsed": False, "gridPos": {"x": 0, "y": self._y, "w": 24, "h": 1}})
        self._y += 1

    def panel(self, kind: str, title: str, targets: list[dict], width: int, height: int, *, description: str = "", unit: str | None = None, source: dict = PROM, **options) -> None:
        self._id += 1
        defaults: dict = {}
        if unit:
            defaults["unit"] = unit
        defaults.update(options.pop("defaults", {}))
        panel = {
            "id": self._id,
            "type": kind,
            "title": title,
            "description": description,
            "datasource": source,
            "gridPos": self._place(width, height),
            "targets": [{"refId": chr(ord("A") + index), "datasource": source, **target} for index, target in enumerate(targets)],
            "fieldConfig": {"defaults": defaults, "overrides": options.pop("overrides", [])},
            "options": options.pop("options", {}),
        }
        panel.update(options)
        self.data["panels"].append(panel)

    def stat(self, title: str, expr: str, *, unit: str | None = None, width: int = 4, description: str = "", thresholds: list[tuple[float | None, str]] | None = None, name: str | None = None) -> None:
        """One number. With `name`, the panel shows that label of the series instead of its value."""
        steps = [{"value": value, "color": color} for value, color in (thresholds or [(None, "text")])]
        target = {"expr": expr, "instant": True, **({"legendFormat": name} if name else {})}
        self.panel("stat", title, [target], width, 4, unit=unit, description=description,
                   defaults={"thresholds": {"mode": "absolute", "steps": steps}, "noValue": "–"},
                   options={"reduceOptions": {"calcs": ["lastNotNull"]}, "colorMode": "value", "graphMode": "none", "textMode": "name" if name else "auto"})

    def series(self, title: str, queries: list[tuple[str, str]], *, unit: str | None = None, width: int = 12, description: str = "", stack: bool = False, minimum: float | None = 0) -> None:
        custom = {"lineWidth": 1, "fillOpacity": 10 if not stack else 40, "showPoints": "never", "stacking": {"mode": "normal" if stack else "none"}}
        defaults: dict = {"custom": custom}
        if minimum is not None:
            defaults["min"] = minimum
        self.panel("timeseries", title, [{"expr": expr, "legendFormat": legend} for expr, legend in queries], width, 8, unit=unit, description=description,
                   defaults=defaults, options={"legend": {"displayMode": "list", "placement": "bottom"}, "tooltip": {"mode": "multi", "sort": "desc"}})

    def logs(self, title: str, expr: str, *, width: int = 24, height: int = 12, description: str = "") -> None:
        self.panel("logs", title, [{"expr": expr}], width, height, source=LOKI, description=description,
                   options={"showTime": True, "wrapLogMessage": True, "prettifyLogMessage": False, "enableLogDetails": True, "sortOrder": "Descending", "dedupStrategy": "none"})

    def variable(self, name: str, label: str, *, kind: str = "textbox", query: str = "", source: dict | None = None, multi: bool = False, default: str = "") -> None:
        item: dict = {"name": name, "label": label, "type": kind}
        if kind == "textbox":
            item.update({"query": default, "current": {"text": default, "value": default}})
        elif kind == "query":
            item.update({"datasource": source, "query": query, "refresh": 2, "multi": multi, "includeAll": True, "allValue": ".+", "current": {"text": "All", "value": "$__all"}})
        elif kind == "custom":
            item.update({"query": query, "multi": multi, "includeAll": True, "allValue": ".+", "current": {"text": "All", "value": "$__all"}})
        self.data["templating"]["list"].append(item)

    def save(self, name: str) -> None:
        write(f"dashboards/{name}.json", json.dumps(self.data, ensure_ascii=False, indent=2) + "\n")


OK_BAD = [(None, "green"), (0.01, "yellow"), (0.05, "red")]

# ---------------------------------------------------------------------- application
app = Board("easymusic-application", "Application", "Requests, errors and latency of the backend, and what people do in the application.", ["application"])
app.row("Now")
app.stat("Replicas up", 'count(up{job="backend"} == 1)', description="Backend replicas that answer Prometheus.", thresholds=[(None, "red"), (1, "green")])
app.stat("Requests / s", "easymusic:http_requests:rate5m", unit="reqps")
app.stat("Errors", "easymusic:http_errors:ratio5m", unit="percentunit", description="Share of requests that ended with a server error (5xx), over five minutes.", thresholds=OK_BAD)
app.stat("Latency p95", "easymusic:http_latency:p95_5m", unit="s", description="95% of requests are answered within this time.", thresholds=[(None, "green"), (0.5, "yellow"), (1, "red")])
app.stat("In progress", "sum(easymusic_http_requests_in_progress)", description="Requests being served right now, over every replica.")
app.stat("Release", 'max by (version) (easymusic_build_info)', description="The version every replica reports.", name="{{version}}")

app.row("Requests")
app.series("Requests by status", [(f'sum by (status) (rate(http_requests_total{{job="backend"}}[{RATE}]))', "{{status}}")], unit="reqps", stack=True)
app.series("Latency", [
    (f'histogram_quantile(0.5, sum by (le) (rate(http_request_duration_seconds_bucket{{job="backend",route!="/metrics"}}[{RATE}])))', "p50"),
    (f'histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{{job="backend",route!="/metrics"}}[{RATE}])))', "p95"),
    (f'histogram_quantile(0.99, sum by (le) (rate(http_request_duration_seconds_bucket{{job="backend",route!="/metrics"}}[{RATE}])))', "p99"),
], unit="s")
app.series("Busiest routes", [(f'topk(8, sum by (method, route) (rate(http_requests_total{{job="backend",route!="/metrics"}}[{RATE}])))', "{{method}} {{route}}")], unit="reqps")
app.series("Slowest routes (p95)", [(f'topk(8, histogram_quantile(0.95, sum by (le, method, route) (rate(http_request_duration_seconds_bucket{{job="backend",route!="/metrics"}}[{RATE}]))))', "{{method}} {{route}}")], unit="s")
app.series("Server errors by route", [(f'sum by (method, route) (rate(http_requests_total{{job="backend",status=~"5.."}}[{RATE}]))', "{{method}} {{route}}")], unit="reqps", description="Empty is good.")
app.series("Requests by replica", [(f'sum by (instance) (rate(http_requests_total{{job="backend"}}[{RATE}]))', "{{instance}}")], unit="reqps", description="The gateway spreads requests evenly; a replica far from the others is worth a look.")

app.row("People")
app.series("Sign-ins by result", [(f'sum by (result) (increase(easymusic_auth_logins_total[{RATE}]))', "{{result}}")], stack=True, width=8)
app.series("Registrations and guests", [
    (f'sum by (role) (increase(easymusic_auth_registrations_total[{RATE}]))', "{{role}}"),
    (f'sum(increase(easymusic_auth_registrations_expired_total[{RATE}]))', "never finished, removed"),
    (f'sum by (event) (increase(easymusic_auth_guests_total[{RATE}]))', "guests {{event}}"),
], width=8, description="Asked for, by role; and those forgotten because the mailed link expired unopened. Guests try public lessons without an account: created, merged into the account they signed in to, removed after going unused.")
app.series("Practice and tests finished", [(f'sum by (kind, passed) (increase(easymusic_attempts_finished_total[{RATE}]))', "{{kind}} passed={{passed}}")], stack=True, width=8)
app.series("Accounts changed by their managers", [(f'sum by (action) (increase(easymusic_auth_account_changes_total[{RATE}]))', "{{action}}")], stack=True, width=24, description="Accounts created, roles and permissions changed, accounts switched off or removed, new passwords asked for, through the panel at admin. Each is in the journal there, with who did it. Rare: a burst of them is worth a look at the journal.")

app.row("Inside")
app.series("Mail", [(f'sum by (result) (increase(easymusic_mail_sent_total[{RATE}]))', "{{result}}")], width=8, description="Nobody signs in without the confirmation mail: 'failed' must stay at zero.")
app.series("Feedback and the team's chat", [
    (f'sum by (kind) (increase(easymusic_feedback_total[{RATE}]))', "written: {{kind}}"),
    (f'sum by (result) (increase(easymusic_notifications_total[{RATE}]))', "to the chat: {{result}}"),
], width=8, description="What people wrote through the form in the foot of the page, and its copies to the team's Telegram chat. A message whose copy 'failed' is in the inbox at admin. all the same.")
app.series("Database pool", [('sum by (state) (easymusic_db_pool_connections)', "{{state}}")], width=8, stack=True, description="Connections of every replica's pool. 'overflow' in use for long means the pool is too small.")
app.series("Content cache", [
    (f'sum(rate(easymusic_content_cache_events_total{{event="hit"}}[{RATE}])) / sum(rate(easymusic_content_cache_events_total[{RATE}]))', "hit ratio"),
], unit="percentunit", width=8)
app.series("Checking of drafts", [
    (f'histogram_quantile(0.95, sum by (le) (rate(easymusic_authoring_validation_seconds_bucket[{RATE}])))', "p95 time"),
], unit="s", width=12, description="How long a teacher waits for a saved draft to be checked.")
app.series("Drafts waiting to be checked", [("sum(easymusic_authoring_validations_waiting)", "waiting")], width=12)

app.row("Errors in the log")
app.logs("Backend errors", '{service="backend", level="ERROR"}', description="Every line leads to its whole request (the 'request' link in its details).")
app.save("application")

# ------------------------------------------------------------------- infrastructure
infra = Board("easymusic-infrastructure", "Infrastructure", "PostgreSQL, the gateway, the containers and the server, and monitoring itself.", ["infrastructure"])
infra.row("Now")
infra.stat("PostgreSQL", "pg_up", thresholds=[(None, "red"), (1, "green")], description="1: the database answers.")
infra.stat("Gateway", "nginx_up", thresholds=[(None, "red"), (1, "green")], description="1: the gateway answers.")
infra.stat("Connections used", "sum(pg_stat_activity_count) / max(pg_settings_max_connections)", unit="percentunit", thresholds=[(None, "green"), (0.6, "yellow"), (0.8, "red")])
infra.stat("Database size", "sum(pg_database_size_bytes{datname!~\"template.*|postgres\"})", unit="bytes")
infra.stat("Disk free", 'min(node_filesystem_avail_bytes{mountpoint="/"} / node_filesystem_size_bytes{mountpoint="/"})', unit="percentunit", thresholds=[(None, "red"), (0.15, "yellow"), (0.3, "green")], description="Needs node-exporter (--profile host).")
infra.stat("Targets down", "count(up == 0) or vector(0)", thresholds=[(None, "green"), (1, "red")], description="Things Prometheus should reach and cannot.")

infra.row("PostgreSQL")
infra.series("Connections by state", [("sum by (state) (pg_stat_activity_count)", "{{state}}")], stack=True)
infra.series("Transactions", [
    (f'sum(rate(pg_stat_database_xact_commit{{datname!~"template.*|postgres"}}[{RATE}]))', "committed"),
    (f'sum(rate(pg_stat_database_xact_rollback{{datname!~"template.*|postgres"}}[{RATE}]))', "rolled back"),
], unit="ops")
infra.series("Rows", [
    (f'sum(rate(pg_stat_database_tup_fetched{{datname!~"template.*|postgres"}}[{RATE}]))', "read"),
    (f'sum(rate(pg_stat_database_tup_inserted{{datname!~"template.*|postgres"}}[{RATE}]) + rate(pg_stat_database_tup_updated{{datname!~"template.*|postgres"}}[{RATE}]) + rate(pg_stat_database_tup_deleted{{datname!~"template.*|postgres"}}[{RATE}]))', "written"),
], unit="ops")
infra.series("Database size", [('pg_database_size_bytes{datname!~"template.*|postgres"}', "{{datname}}")], unit="bytes")

infra.row("Copies of the database (docker-compose.backup.yml)")
infra.stat("Newest copy", "time() - max(easymusic_backup_last_success_timestamp_seconds)", unit="s", width=6, thresholds=[(None, "green"), (129600, "yellow"), (172800, "red")], description="How long ago the newest copy in the bucket was made.")
infra.stat("Latest attempt", "min(easymusic_backup_last_status)", width=6, thresholds=[(None, "red"), (1, "green")], description="1: the latest attempt to copy every database succeeded.")
infra.series("Size of a copy", [("easymusic_backup_last_size_bytes", "{{database}}")], unit="bytes", width=6)
infra.series("Time a copy takes", [("easymusic_backup_last_duration_seconds", "{{database}}")], unit="s", width=6)

infra.row("Gateway")
infra.series("Connections", [("nginx_connections_active", "active"), ("nginx_connections_waiting", "idle keep-alive")])
infra.series("Requests", [(f"rate(nginx_http_requests_total[{RATE}])", "requests")], unit="reqps", description="Everything the gateway serves: the API and the static application.")

infra.row("Containers and the server (--profile host)")
infra.series("CPU by service", [(f'sum by (container_label_com_docker_compose_service) (rate(container_cpu_usage_seconds_total{{container_label_com_docker_compose_service!=""}}[{RATE}]))', "{{container_label_com_docker_compose_service}}")], unit="percentunit")
infra.series("Memory by service", [('sum by (container_label_com_docker_compose_service) (container_memory_working_set_bytes{container_label_com_docker_compose_service!=""})', "{{container_label_com_docker_compose_service}}")], unit="bytes")
infra.series("Server memory", [("node_memory_MemTotal_bytes - node_memory_MemAvailable_bytes", "used"), ("node_memory_MemTotal_bytes", "total")], unit="bytes")
infra.series("Disk", [('node_filesystem_size_bytes{mountpoint="/"} - node_filesystem_avail_bytes{mountpoint="/"}', "used"), ('node_filesystem_size_bytes{mountpoint="/"}', "total")], unit="bytes")

infra.row("Monitoring")
infra.series("Targets", [("up", "{{job}} {{instance}}")], width=12, description="1: reached, 0: not.", minimum=0)
infra.series("Log lines received", [(f'sum by (service) (rate(loki_distributor_lines_received_total[{RATE}]))', "lines / s")], width=12, unit="cps")
infra.save("infrastructure")

# ------------------------------------------------------------------------------ logs
logs = Board("easymusic-logs", "Logs", "The logs of every container, searched by service, level, text and request.", ["logs"])
logs.variable("service", "Service", kind="query", source=LOKI, query="label_values(service)", multi=True)
logs.variable("level", "Level", kind="custom", query="DEBUG,INFO,WARNING,ERROR,CRITICAL", multi=True)
logs.variable("search", "Text or request id", kind="textbox")
SELECTOR = '{service=~"$service"}'
logs.row("Volume")
logs.panel("timeseries", "Lines by service", [{"expr": f'sum by (service) (count_over_time({SELECTOR} |= "$search" [$__auto]))', "legendFormat": "{{service}}"}], 12, 7, source=LOKI,
           defaults={"custom": {"drawStyle": "bars", "fillOpacity": 60, "stacking": {"mode": "normal"}}, "min": 0}, options={"legend": {"displayMode": "list", "placement": "bottom"}, "tooltip": {"mode": "multi"}})
logs.panel("timeseries", "Backend lines by level", [{"expr": 'sum by (level) (count_over_time({service="backend", level=~"$level"} [$__auto]))', "legendFormat": "{{level}}"}], 12, 7, source=LOKI,
           defaults={"custom": {"drawStyle": "bars", "fillOpacity": 60, "stacking": {"mode": "normal"}}, "min": 0}, options={"legend": {"displayMode": "list", "placement": "bottom"}, "tooltip": {"mode": "multi"}})
logs.row("Lines")
logs.logs("Lines", f'{SELECTOR} |= "$search"', description="Type a request id above to see one request in the gateway's log and the backend's.")
logs.row("Worth a look")
logs.logs("Slow requests (over a second)", '{service="backend", logger="app.http"} | json | duration_ms > 1000', height=9, width=12)
logs.logs("Failed requests (5xx)", '{service="backend", logger="app.http"} | json | status >= 500', height=9, width=12)
logs.save("logs")

if stale:
    sys.exit("out of date, run build_dashboards.py: " + ", ".join(stale))
print("up to date" if CHECK else "written")
