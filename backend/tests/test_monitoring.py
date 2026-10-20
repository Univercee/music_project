"""The monitoring configuration agrees with the application it watches.

The tools check their own files (promtool, amtool, alloy: see the `monitoring`
job of CI). What they cannot know is checked here: that every metric a
dashboard or an alert asks for is one somebody exports, that every alert has a
runbook, that the dashboards on disk are what their generator writes.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from prometheus_client import Counter, Gauge, Histogram

from app.core import metrics

ROOT = Path(__file__).resolve().parents[2]
MONITORING = ROOT / "infra" / "monitoring"
DASHBOARDS = sorted((MONITORING / "grafana" / "dashboards").glob("*.json"))
RULES = sorted((MONITORING / "prometheus" / "rules").glob("*.yml"))

# Metrics of the exporters and of the monitoring tools themselves, by prefix.
# `easymusic_backup_` comes from the backup container (infra/backup/common.sh), `easymusic_tls_`
# from the certificates container (infra/tls/entrypoint.sh) and `easymusic_mail_queue_`,
# `easymusic_mail_dkim_` from the mail container (infra/mail/entrypoint.sh), not from the backend.
EXPORTED = (
    "pg_", "nginx_", "node_", "container_", "loki_", "easymusic_backup_", "easymusic_tls_",
    "easymusic_mail_queue_", "easymusic_mail_dkim_", "up",
)  # fmt: skip
# Words of PromQL and LogQL that look like metric names to the pattern below.
WORDS = {
    "sum", "rate", "increase", "by", "le", "max", "min", "count", "topk", "or", "and", "on",
    "histogram_quantile", "absent", "vector", "changes", "count_over_time", "json", "ge", "if",
    "end", "else", "without", "avg", "group_left", "ignoring", "unless", "bool", "offset",
    "time", "max_over_time", "min_over_time",
}  # fmt: skip


def own_metrics() -> set[str]:
    """Every series name the application exposes, with the suffixes its types add."""
    names: set[str] = set()
    for metric in vars(metrics).values():
        if isinstance(metric, Histogram):
            names |= {f"{metric._name}_{suffix}" for suffix in ("bucket", "sum", "count")}
        elif isinstance(metric, Counter):
            names.add(f"{metric._name}_total")
        elif isinstance(metric, Gauge):
            names.add(metric._name)
    return names


def recorded() -> set[str]:
    return set(re.findall(r"record: (\S+)", "\n".join(path.read_text("utf-8") for path in RULES)))


def metric_names(expression: str) -> set[str]:
    """Names of series in a PromQL expression: identifiers that are not functions or labels."""
    bare = re.sub(r"\{[^}]*\}|\[[^\]]*\]|\"[^\"]*\"|\$\w+", " ", expression)
    bare = re.sub(r"\b(by|without|on|ignoring)\s*\([^)]*\)", " ", bare)
    return {name for name in re.findall(r"[a-zA-Z_:][a-zA-Z0-9_:]*", bare) if name not in WORDS}


def known(name: str) -> bool:
    return name in own_metrics() or name in recorded() or name.startswith(EXPORTED)


def panels(board: dict[str, object]) -> list[dict[str, object]]:
    return [panel for panel in board["panels"] if panel["type"] != "row"]  # type: ignore[index, union-attr]


@pytest.mark.parametrize("path", DASHBOARDS, ids=lambda path: path.stem)
def test_a_dashboard_reads_only_what_is_exported(path: Path) -> None:
    board = json.loads(path.read_text("utf-8"))
    assert board["uid"].startswith("easymusic-") and board["title"]
    assert len({panel["id"] for panel in board["panels"]}) == len(board["panels"])
    for panel in panels(board):
        assert panel["title"], path.name
        # Only the two sources that provisioning creates.
        assert panel["datasource"]["uid"] in {"prometheus", "loki"}, panel["title"]  # type: ignore[index]
        for target in panel["targets"]:  # type: ignore[union-attr]
            if panel["datasource"]["type"] != "prometheus":  # type: ignore[index]
                continue
            unknown = {name for name in metric_names(target["expr"]) if not known(name)}
            assert not unknown, f"{path.name}, {panel['title']}: nobody exports {unknown}"


def test_there_is_a_dashboard_for_the_application_the_infrastructure_and_the_logs() -> None:
    assert [path.stem for path in DASHBOARDS] == ["application", "infrastructure", "logs"]
    uids = [json.loads(path.read_text("utf-8"))["uid"] for path in DASHBOARDS]
    assert len(set(uids)) == len(uids)


def test_every_metric_of_the_application_is_on_a_dashboard_or_in_an_alert() -> None:
    """A metric nobody looks at is only a cost: either show it or drop it."""
    used = "\n".join(path.read_text("utf-8") for path in [*DASHBOARDS, *RULES])
    unused = sorted(
        metric._name
        for metric in vars(metrics).values()
        if isinstance(metric, Counter | Gauge | Histogram) and metric._name not in used
    )
    assert unused == []


def test_the_dashboards_on_disk_are_what_their_generator_writes() -> None:
    done = subprocess.run(
        [sys.executable, str(MONITORING / "grafana" / "build_dashboards.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr


def alerts() -> list[tuple[str, str]]:
    """Every alert with the block of YAML that defines it, from Prometheus' and Loki's rules."""
    files = [*RULES, *sorted((MONITORING / "loki" / "rules").rglob("*.yml"))]
    found: list[tuple[str, str]] = []
    for path in files:
        blocks = re.split(r"\n\s+- alert: ", path.read_text("utf-8"))[1:]
        found += [(block.split("\n", 1)[0].strip(), block) for block in blocks]
    return found


def test_every_alert_says_how_bad_it_is_what_is_wrong_and_what_to_do() -> None:
    documented = (ROOT / "docs" / "monitoring.md").read_text("utf-8")
    names = [name for name, _ in alerts()]
    assert len(names) >= 17 and len(set(names)) == len(names)
    for name, block in alerts():
        assert re.search(r"severity: (warning|critical)\b", block), name
        assert "summary: " in block and "description: " in block, name
        runbook = re.search(r"runbook: (\S+)", block)
        assert runbook, name
        # The section the alert points to exists, and the alert is listed in the document.
        assert f'<a id="{runbook.group(1)}"></a>' in documented, f"{name}: no runbook section"
        assert f"`{name}`" in documented, f"{name} is not described in docs/monitoring.md"


def test_alerts_about_the_application_ask_for_metrics_that_exist() -> None:
    # An expression runs from `expr:` to the next key of the rule or to the next rule.
    ends = r"\n\s+(?:for|labels|annotations):|\n\s+- (?:record|alert):|\n\n|\Z"
    pattern = re.compile(rf"expr: (?:>\n)?((?:.|\n)*?)(?={ends})")
    checked = 0
    for path in RULES:
        for expression in pattern.findall(path.read_text("utf-8")):
            unknown = {name for name in metric_names(expression) if not known(name)}
            assert not unknown, f"{path.name}: nobody exports {unknown}"
            checked += 1
    assert checked >= 15


def test_what_is_inhibited_and_what_inhibits_are_real_alerts() -> None:
    names = {name for name, _ in alerts()}
    for template in ("telegram.yml", "silent.yml"):
        text = (MONITORING / "alertmanager" / template).read_text("utf-8")
        mentioned = set(re.findall(r'alertname=~?"([^"]+)"', text))
        for group in mentioned:
            assert set(group.split("|")) <= names, f"{template}: {group}"


def test_the_gateway_does_not_publish_metrics_or_its_status_page() -> None:
    for name in ("prod.conf", "dev.conf"):
        text = (ROOT / "infra" / "gateway" / name).read_text("utf-8")
        public, status = text.split("listen 8081;")
        # The public server proxies the API and the pages; /metrics is neither.
        assert "/metrics" not in public
        assert "stub_status" in status and "stub_status" not in public
    for compose in (
        "docker-compose.yml",
        "docker-compose.prod.yml",
        "docker-compose.monitoring.yml",
    ):
        ports = re.findall(r'- "([^"]+)"', (ROOT / compose).read_text("utf-8"))
        assert not [port for port in ports if "8081" in port], compose


def test_every_interface_of_monitoring_is_published_on_the_loopback_only() -> None:
    text = (ROOT / "docker-compose.monitoring.yml").read_text("utf-8")
    published = re.findall(r'- "([^"]*\$\{[A-Z_]+PORT[^"]*)"', text)
    assert len(published) >= 4
    assert all(port.startswith("127.0.0.1:") for port in published), published


def seconds(duration: str) -> int:
    return int(duration[:-1]) * {"s": 1, "m": 60, "h": 3600}[duration[-1]]


def test_monitoring_cannot_take_the_processor_from_the_application() -> None:
    text = (ROOT / "docker-compose.monitoring.yml").read_text("utf-8")
    shares = {
        size: float(default)
        for size, default in re.findall(r"&cpus-(\w+) \$\{MONITORING_CPUS_[A-Z]+:-([\d.]+)\}", text)
    }
    assert set(shares) == {"large", "medium", "small"}

    services = re.split(
        r"\n  (?=[a-z][a-z-]*:\n)", text.split("\nservices:\n")[1].split("\nvolumes:\n")[0]
    )
    taken = 0.0
    for service in services:
        name = service.split(":")[0].strip()
        if "\n    image:" not in service and "\n    build:" not in service:
            continue  # the application's own service, with settings added to it here
        share = re.search(r"\n    cpus: (?:\*cpus-(\w+)|([\d.]+))\n", service + "\n")
        assert share, f"{name} may take as much of the processor as it likes"
        if 'restart: "no"' not in service:  # what runs once and ends is not counted
            taken += shares[share[1]] if share[1] else float(share[2])
    # A server with two cores, 80 % of it at most, and a tenth of it the application's own.
    assert taken <= 2 * 0.8 - 0.2, taken


def test_nothing_is_asked_more_often_than_it_can_answer() -> None:
    prometheus = (MONITORING / "prometheus" / "prometheus.yml").read_text("utf-8")
    intervals = [seconds(found) for found in re.findall(r"scrape_interval: (\w+)", prometheus)]
    longest = max(intervals)

    compose = (ROOT / "docker-compose.monitoring.yml").read_text("utf-8")
    housekeeping = re.search(r"--housekeeping_interval=(\w+)", compose)
    containers = re.search(
        r"job_name: containers\n(?:\s*#.*\n)*\s*scrape_interval: (\w+)", prometheus
    )
    assert housekeeping and containers
    assert seconds(containers[1]) >= seconds(housekeeping[1])

    # A rate needs two points at least: every window holds two scrapes, with one to spare.
    windows = re.findall(r"\[(\d+[smh])\]", "\n".join(path.read_text("utf-8") for path in RULES))
    assert windows and min(seconds(window) for window in windows) >= 3 * longest

    # Grafana takes its shortest step, and four of them for `$__rate_interval`, from here.
    datasources = (
        MONITORING / "grafana" / "provisioning" / "datasources" / "datasources.yml"
    ).read_text("utf-8")
    step = re.search(r"timeInterval: (\w+)", datasources)
    assert step and seconds(step[1]) == longest
