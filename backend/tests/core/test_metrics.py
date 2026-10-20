"""What Prometheus reads: the metrics of the application, in one process and in several."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from prometheus_client import Counter, Gauge, Histogram

from app.core import metrics

BACKEND = Path(__file__).resolve().parents[2]


def value(text: str, sample: str) -> float:
    """The value of one sample line, like `easymusic_mail_sent_total{result="ok"}`."""
    match = re.search(rf"^{re.escape(sample)} (\S+)$", text, flags=re.MULTILINE)
    assert match, f"{sample} is not in the output"
    return float(match.group(1))


def declared() -> dict[str, Counter | Gauge | Histogram]:
    return {
        name: metric
        for name, metric in vars(metrics).items()
        if isinstance(metric, Counter | Gauge | Histogram)
    }


def test_every_metric_of_the_application_is_declared_in_one_place_and_documented() -> None:
    found = declared()
    assert len(found) >= 10
    for name, metric in found.items():
        assert metric._documentation, name
        # Ours are told apart from those of the exporters by a prefix; the two HTTP ones
        # keep the names every dashboard for web services expects.
        assert metric._name.startswith(("easymusic_", "http_request")), name


def test_labels_come_from_small_fixed_sets_never_from_data() -> None:
    allowed = {"method", "route", "status", "version", "state", "result", "role", "kind", "passed"}
    allowed.add("event")
    # What a manager did to an account: the fixed actions of auth/audit.py.
    allowed.add("action")
    for name, metric in declared().items():
        assert set(metric._labelnames) <= allowed, name
    # No label can carry an id: those grow without bound.
    assert not {"user", "user_id", "course", "lesson", "attempt", "path", "email"} & allowed


def test_the_output_is_what_prometheus_reads() -> None:
    metrics.MAIL_SENT.labels("ok").inc()
    body, content_type = metrics.exposition()
    text = body.decode()
    assert content_type.startswith("text/plain")
    assert value(text, 'easymusic_mail_sent_total{result="ok"}') >= 1
    assert "# HELP easymusic_mail_sent_total Mails handed to the mail server" in text
    assert "# TYPE easymusic_db_pool_connections gauge" in text


def test_a_sampler_runs_before_every_scrape_until_it_is_taken_away() -> None:
    calls: list[int] = []
    stop = metrics.register_sampler(lambda: calls.append(1))
    metrics.exposition()
    metrics.sample()
    assert len(calls) == 2
    stop()
    metrics.exposition()
    assert len(calls) == 2
    stop()  # taking it away twice is harmless


WORKER = """
import sys
from app.core import metrics
metrics.MAIL_SENT.labels("ok").inc(int(sys.argv[1]))
metrics.DB_POOL.labels("checked_out").set(int(sys.argv[1]))
metrics.BUILD_INFO.labels("1.2.3").set(1)
if len(sys.argv) > 2:
    sys.stdout.write(metrics.exposition()[0].decode())
"""


def test_several_workers_are_summed(tmp_path: Path) -> None:
    """A scrape reaches one worker; it must answer for all of them."""
    environment = {**os.environ, metrics.MULTIPROC_DIR_VARIABLE: str(tmp_path)}

    def worker(*arguments: str) -> str:
        done = subprocess.run(
            [sys.executable, "-c", WORKER, *arguments],
            cwd=BACKEND,
            env=environment,
            capture_output=True,
            text=True,
            check=True,
        )
        return done.stdout

    worker("2")
    text = worker("3", "report")

    # A counter is the sum of what every worker counted.
    assert value(text, 'easymusic_mail_sent_total{result="ok"}') == 5
    # The release is one fact, however many workers state it.
    assert value(text, 'easymusic_build_info{version="1.2.3"}') == 1
    # A gauge of a live process: the first worker has exited, so only the second counts.
    # (Windows cannot remove a file that is still mapped, so there the first one lingers;
    # the application runs on Linux.)
    expected = 5 if sys.platform == "win32" else 3
    assert value(text, 'easymusic_db_pool_connections{state="checked_out"}') == expected


def test_one_process_needs_no_directory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(metrics.MULTIPROC_DIR_VARIABLE, raising=False)
    assert (
        b"easymusic_build_info" in metrics.exposition()[0]
        or b"easymusic_mail_sent_total" in (metrics.exposition()[0])
    )
