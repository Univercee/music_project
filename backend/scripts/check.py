"""Whether what the installation depends on answers: run after every deployment.

    docker compose exec backend python -m scripts.check

Each check says ok, warn, skip or FAIL, one line each:

    database     reached, and its migrations are those of this release
    mail         the SMTP server takes a connection and signs the account in (core/mail.py)
    telegram     the bot's token is valid and the bot sees the chat, through the proxy
                 when there is one (core/notify.py)
    errors       the server of the error reports (GlitchTip) answers
    settings     nothing is left in the environment that should not be

Only connections: nothing is sent to anybody. What is not configured is skipped. The
exit status is 1 when any check failed, which turns a deployment red
(infra/deploy/release.sh check).
"""

from __future__ import annotations

import asyncio
import sys
import urllib.error
import urllib.request
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text

from app.core.config import Settings, get_settings
from app.core.db import Database
from app.core.mail import Mailer, MailError, SmtpMailer, build_mailer
from app.core.notify import Notifier, NotifyError, TelegramNotifier, build_notifier

Status = Literal["ok", "warn", "skip", "FAIL"]
ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


@dataclass(frozen=True)
class Result:
    name: str
    status: Status
    detail: str

    def line(self) -> str:
        return f"{self.status:<5} {self.name}: {self.detail}"


def head_revision() -> str:
    """The newest migration of this release."""
    head = ScriptDirectory.from_config(Config(str(ALEMBIC_INI))).get_current_head()
    assert head is not None, "the release has no migrations"
    return head


async def check_database(settings: Settings) -> Result:
    database = Database(settings)
    try:
        async with database.session_factory() as session:
            version = (
                await session.execute(text("SELECT version_num FROM alembic_version"))
            ).scalar()
    except Exception as exc:
        return Result("database", "FAIL", f"not reached: {type(exc).__name__}: {exc}")
    finally:
        await database.dispose()
    head = head_revision()
    if version != head:
        return Result("database", "FAIL", f"migrations at {version}, this release needs {head}")
    return Result("database", "ok", f"reached, migrations at {head}")


async def check_mail(mailer: Mailer, settings: Settings) -> Result:
    if not isinstance(mailer, SmtpMailer):
        return Result("mail", "skip", "no mail server (APP_SMTP_HOST): mail is only logged")
    try:
        await mailer.verify()
    except MailError as exc:
        return Result("mail", "FAIL", str(exc))
    return Result("mail", "ok", f"{settings.smtp_host}:{settings.smtp_port} takes mail")


async def check_telegram(notifier: Notifier) -> Result:
    if not isinstance(notifier, TelegramNotifier):
        return Result("telegram", "skip", "no chat (TG_BOT_TOKEN, TG_BOT_ADMIN_ID)")
    try:
        await notifier.verify()
    except NotifyError as exc:
        return Result("telegram", "FAIL", str(exc))
    return Result("telegram", "ok", f"the bot sees the chat{notifier.via}")


def _answers(url: str, timeout: float) -> None:
    try:
        with urllib.request.urlopen(url, timeout=timeout):
            pass
    except urllib.error.HTTPError:
        # An answer, whatever it says: the server is there.
        pass


async def check_error_reports(settings: Settings, timeout: float = 10) -> Result:
    dsn = settings.error_reporting_dsn
    if not dsn:
        return Result("errors", "skip", "no error reports (APP_ERROR_REPORTING_DSN)")
    parts = urlsplit(dsn)
    if not (parts.scheme and parts.hostname and parts.username):
        return Result("errors", "FAIL", "APP_ERROR_REPORTING_DSN is no DSN (scheme://key@host/id)")
    # Not the DSN itself: it holds the key.
    server = f"{parts.scheme}://{parts.hostname}" + (f":{parts.port}" if parts.port else "")
    try:
        await asyncio.to_thread(_answers, f"{server}/", timeout)
    except (OSError, ValueError) as exc:
        return Result("errors", "FAIL", f"{server} does not answer: {exc}")
    return Result("errors", "ok", f"{server} answers")


def check_settings(settings: Settings) -> Result:
    if settings.root_password:
        # Read once, when the root account is created; afterwards only a copy to steal.
        return Result(
            "settings",
            "warn",
            "APP_ROOT_PASSWORD is still set: once root exists it is not read, remove it",
        )
    return Result("settings", "ok", "nothing left that should not be")


async def run_checks(
    settings: Settings,
    *,
    mailer: Mailer | None = None,
    notifier: Notifier | None = None,
    database: Callable[[Settings], Awaitable[Result]] = check_database,
) -> list[Result]:
    return [
        await database(settings),
        await check_mail(mailer or build_mailer(settings), settings),
        await check_telegram(notifier or build_notifier(settings)),
        await check_error_reports(settings),
        check_settings(settings),
    ]


def main() -> int:
    results = asyncio.run(run_checks(get_settings()))
    for result in results:
        print(result.line())
    return 1 if any(result.status == "FAIL" for result in results) else 0


if __name__ == "__main__":
    sys.exit(main())
