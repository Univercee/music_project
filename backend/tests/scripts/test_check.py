"""The checks after a deployment (scripts/check.py): each says what it found, nobody is
sent anything, and only a failure fails the run."""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest

from app.core.config import Settings
from app.core.mail import LogMailer, SmtpMailer
from app.core.notify import LogNotifier, TelegramNotifier
from scripts import check
from scripts.check import Result, run_checks
from tests.core.test_mail import FakeSmtpServer, smtp_settings

SECRET = "x" * 40


class Answer(io.BytesIO):
    def __enter__(self) -> Answer:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


async def reached(_: Settings) -> Result:
    return Result("database", "ok", "reached")


def by_name(results: list[Result]) -> dict[str, Result]:
    return {result.name: result for result in results}


async def test_what_is_not_configured_is_skipped_and_fails_nothing() -> None:
    settings = Settings(secret_key=SECRET, smtp_host="", root_password="")
    results = by_name(
        await run_checks(settings, mailer=LogMailer(), notifier=LogNotifier(), database=reached)
    )
    assert {name: r.status for name, r in results.items()} == {
        "database": "ok",
        "mail": "skip",
        "telegram": "skip",
        "errors": "skip",
        "settings": "ok",
    }


async def test_a_mail_server_that_answers_is_ok_and_is_sent_nothing() -> None:
    async with FakeSmtpServer() as server:
        settings = smtp_settings(server.port)
        result = await check.check_mail(SmtpMailer(settings), settings)
    assert result.status == "ok"
    spoken = [command.upper() for command in server.commands]
    assert spoken[0] == "EHLO" and "NOOP" in spoken and "DATA" not in spoken


async def test_a_mail_server_that_is_away_fails() -> None:
    async with FakeSmtpServer() as server:
        port = server.port
    settings = smtp_settings(port)
    result = await check.check_mail(SmtpMailer(settings), settings)
    assert result.status == "FAIL" and f"127.0.0.1:{port}" in result.detail


def telegram(monkeypatch: pytest.MonkeyPatch, answer: dict[str, Any] | Exception) -> list[str]:
    asked: list[str] = []

    def urlopen(url: str, timeout: float) -> Answer:
        asked.append(url)
        if isinstance(answer, Exception):
            raise answer
        return Answer(json.dumps(answer).encode())

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    return asked


async def test_telegram_is_asked_about_the_chat_not_written_to(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked = telegram(monkeypatch, {"ok": True, "result": {"id": -100500}})
    result = await check.check_telegram(TelegramNotifier("123:token", "-100500"))
    assert result.status == "ok"
    [url] = asked
    assert "/getChat?chat_id=-100500" in url and "sendMessage" not in url


async def test_telegram_reached_through_a_proxy_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    def through(_: urllib.request.OpenerDirector, url: str, timeout: float) -> Answer:
        return Answer(json.dumps({"ok": True, "result": {"id": 1}}).encode())

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", through)
    notifier = TelegramNotifier("123:token", "1", proxy="http://u:s3cret@proxy.example:3128")
    result = await check.check_telegram(notifier)
    assert (result.status, result.detail) == (
        "ok",
        "the bot sees the chat through the proxy proxy.example:3128",
    )


@pytest.mark.parametrize(
    "answer",
    [{"ok": False, "description": "Bad Request: chat not found"}, urllib.error.URLError("down")],
)
async def test_a_chat_the_bot_does_not_see_fails_without_showing_the_token(
    monkeypatch: pytest.MonkeyPatch, answer: dict[str, Any] | Exception
) -> None:
    telegram(monkeypatch, answer)
    result = await check.check_telegram(TelegramNotifier("123:token", "1"))
    assert result.status == "FAIL" and "123:token" not in result.detail


async def test_the_error_server_is_only_asked_whether_it_is_there(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[str] = []

    def urlopen(url: str, timeout: float) -> Answer:
        asked.append(url)
        # GlitchTip answers the bare address with an error page: it is there all the same.
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)  # type: ignore[arg-type]

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    settings = Settings(secret_key=SECRET, error_reporting_dsn="https://key@glitchtip:8000/1")
    result = await check.check_error_reports(settings)
    assert result.status == "ok"
    assert asked == ["https://glitchtip:8000/"]
    assert "key" not in result.detail


async def test_an_error_server_that_is_away_or_a_dsn_that_is_none_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def urlopen(url: str, timeout: float) -> Answer:
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    away = Settings(secret_key=SECRET, error_reporting_dsn="https://key@glitchtip/1")
    assert (await check.check_error_reports(away)).status == "FAIL"
    wrong = Settings(secret_key=SECRET, error_reporting_dsn="glitchtip")
    assert (await check.check_error_reports(wrong)).status == "FAIL"


def test_a_root_password_left_in_the_environment_is_a_warning_not_a_failure() -> None:
    result = check.check_settings(Settings(secret_key=SECRET, root_password="still-here"))
    assert result.status == "warn" and "APP_ROOT_PASSWORD" in result.detail


async def test_a_database_that_is_away_fails() -> None:
    settings = Settings(secret_key=SECRET, database_url="postgresql+asyncpg://u:p@127.0.0.1:1/x")
    result = await check.check_database(settings)
    assert result.status == "FAIL" and "not reached" in result.detail


def test_the_head_is_the_newest_migration_of_the_release() -> None:
    versions = Path(check.ALEMBIC_INI).parent / "migrations" / "versions"
    newest = sorted(path.name for path in versions.glob("*.py"))[-1]
    assert f"_{check.head_revision()}_" in newest


def test_only_a_failure_fails_the_run(monkeypatch: pytest.MonkeyPatch, capsys: Any) -> None:
    results = [Result("a", "ok", "fine"), Result("b", "warn", "hm"), Result("c", "skip", "-")]

    async def fine(_: Settings) -> list[Result]:
        return results

    monkeypatch.setattr(check, "run_checks", fine)
    monkeypatch.setattr(check, "get_settings", lambda: Settings(secret_key=SECRET))
    assert check.main() == 0
    assert capsys.readouterr().out.splitlines() == ["ok    a: fine", "warn  b: hm", "skip  c: -"]

    async def failing(_: Settings) -> list[Result]:
        return [*results, Result("d", "FAIL", "down")]

    monkeypatch.setattr(check, "run_checks", failing)
    assert check.main() == 1
