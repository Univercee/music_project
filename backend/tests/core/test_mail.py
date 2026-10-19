"""The mail port: the SMTP adapter talks real SMTP, the others never touch the network."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from email import message_from_string
from email.header import decode_header, make_header
from email.utils import parsedate_to_datetime

import pytest

from app.auth.mail import verification_link, verification_mail
from app.core.config import Settings
from app.core.mail import (
    LogMailer,
    Mail,
    MailError,
    MemoryMailer,
    SmtpMailer,
    build_mailer,
)

MAIL = Mail(
    to="anna@example.com", subject="Подтвердите e-mail", text="Ссылка: http://x/y?token=abc"
)


class FakeSmtpServer:
    """Just enough of an SMTP server to accept one message and keep what it was told."""

    def __init__(self) -> None:
        self.commands: list[str] = []
        self.data = ""
        self.port = 0
        self._server: asyncio.Server | None = None

    async def __aenter__(self) -> FakeSmtpServer:
        self._server = await asyncio.start_server(self._serve, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *_: object) -> None:
        assert self._server is not None
        self._server.close()
        await self._server.wait_closed()

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        def say(line: str) -> None:
            writer.write(f"{line}\r\n".encode())

        say("220 fake ready")
        while line := (await reader.readline()).decode().rstrip("\r\n"):
            self.commands.append(line.split(" ")[0].upper())
            verb = self.commands[-1]
            if verb == "EHLO":
                say("250-fake")
                say("250 AUTH PLAIN")
            elif verb == "AUTH":
                say("235 welcome")
            elif verb == "DATA":
                say("354 go on")
                body = await reader.readuntil(b"\r\n.\r\n")
                self.data = body[:-5].decode()
                say("250 accepted")
            elif verb == "QUIT":
                say("221 bye")
                break
            else:
                self.commands[-1] = line
                say("250 ok")
            await writer.drain()
        await writer.drain()
        writer.close()


def smtp_settings(port: int, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "smtp_host": "127.0.0.1",
        "smtp_port": port,
        "smtp_starttls": False,
        "mail_from": "noreply@example.com",
        "smtp_timeout_seconds": 3,
        **overrides,
    }
    return Settings(**values)  # type: ignore[arg-type]


async def test_the_smtp_adapter_delivers_the_message() -> None:
    async with FakeSmtpServer() as server:
        await SmtpMailer(smtp_settings(server.port)).send(MAIL)

    assert server.commands[0] == "EHLO"
    spoken = " ".join(server.commands).lower()
    assert "mail from:<noreply@example.com>" in spoken
    assert "rcpt to:<anna@example.com>" in spoken
    assert "AUTH" not in server.commands  # no account configured: none is presented
    message = message_from_string(server.data)
    assert message["To"] == "anna@example.com" and message["From"] == "noreply@example.com"
    # Non-ASCII subjects and bodies survive the trip.
    assert str(make_header(decode_header(message["Subject"]))) == "Подтвердите e-mail"
    body = message.get_payload(decode=True)
    assert isinstance(body, bytes)
    assert "http://x/y?token=abc" in body.decode(message.get_content_charset() or "utf-8")


async def test_a_message_says_when_and_whose_it_is_and_that_nobody_wrote_it() -> None:
    async with FakeSmtpServer() as server:
        settings = smtp_settings(server.port, mail_from="EasyMusic <noreply@easymusic.online>")
        await SmtpMailer(settings).send(MAIL)

    # The name is shown; the envelope is the address alone.
    assert "mail from:<noreply@easymusic.online>" in " ".join(server.commands).lower()
    message = message_from_string(server.data)
    assert message["From"] == "EasyMusic <noreply@easymusic.online>"
    sent_at = parsedate_to_datetime(message["Date"])
    assert sent_at.utcoffset() == timedelta(0)
    assert abs((datetime.now(UTC) - sent_at).total_seconds()) < 60
    assert message["Message-ID"].endswith("@easymusic.online>")
    assert message["Auto-Submitted"] == "auto-generated"


def test_every_message_has_an_id_of_its_own() -> None:
    mailer = SmtpMailer(smtp_settings(25))
    first, second = mailer.message(MAIL)["Message-ID"], mailer.message(MAIL)["Message-ID"]
    assert first != second
    assert first.endswith("@example.com>")


async def test_it_signs_in_when_an_account_is_configured_and_sends_as_it() -> None:
    async with FakeSmtpServer() as server:
        settings = smtp_settings(
            server.port, mail_from="", smtp_username="me@example.com", smtp_password="app-password"
        )
        await SmtpMailer(settings).send(MAIL)

    assert "AUTH" in server.commands
    # Without an explicit sender the account itself is the sender (what Google expects).
    assert message_from_string(server.data)["From"] == "me@example.com"


async def test_an_unreachable_server_is_a_mail_error_not_a_crash() -> None:
    async with FakeSmtpServer() as server:
        port = server.port
    # The server is gone now: nothing listens on that port.
    with pytest.raises(MailError, match=r"could not send mail through 127\.0\.0\.1"):
        await SmtpMailer(smtp_settings(port)).send(MAIL)


async def test_without_a_server_mail_goes_to_the_log(caplog: pytest.LogCaptureFixture) -> None:
    mailer = build_mailer(Settings(smtp_host=""))
    assert isinstance(mailer, LogMailer)
    with caplog.at_level(logging.WARNING, logger="app.core.mail"):
        await mailer.send(MAIL)
    assert "anna@example.com" in caplog.text and "token=abc" in caplog.text


def test_a_configured_server_is_used() -> None:
    assert isinstance(build_mailer(Settings(smtp_host="smtp.gmail.com")), SmtpMailer)


async def test_the_memory_mailer_keeps_the_latest_mail_per_address() -> None:
    mailer = MemoryMailer()
    await mailer.send(Mail(to="a@example.com", subject="first", text="1"))
    await mailer.send(Mail(to="b@example.com", subject="other", text="2"))
    await mailer.send(Mail(to="a@example.com", subject="second", text="3"))
    assert mailer.last_to("A@example.com").subject == "second"
    with pytest.raises(LookupError):
        mailer.last_to("nobody@example.com")


@pytest.mark.parametrize(
    ("locale", "subject"),
    [
        ("en", "Confirm your e-mail for EasyMusic"),
        ("ru", "Подтвердите e-mail для EasyMusic"),
        ("zh-CN", "请确认您在 EasyMusic 的邮箱"),
        ("fr", "Confirm your e-mail for EasyMusic"),  # unknown: English
    ],
)
def test_the_confirmation_mail_is_written_in_the_language_of_the_account(
    locale: str, subject: str
) -> None:
    mail = verification_mail(
        to="anna@example.com",
        name="Anna",
        locale=locale,
        public_url="https://learn.example.com/",
        token="a b+c",
        ttl_hours=48,
        app_name="EasyMusic",
    )
    assert mail.subject == subject and mail.to == "anna@example.com"
    assert "Anna" in mail.text and "48" in mail.text
    # The link points at the application, with the token safe to put in a URL.
    assert "https://learn.example.com/verify-email?token=a%20b%2Bc" in mail.text


@pytest.mark.parametrize(
    ("locale", "subject", "phrase"),
    [
        ("en", "Finish creating your EasyMusic account", "choose a password"),
        ("ru", "Завершите регистрацию в EasyMusic", "задайте пароль"),
        ("zh", "完成 EasyMusic 账号的注册", "设置密码"),
    ],
)
def test_an_account_without_a_password_is_told_to_choose_one(
    locale: str, subject: str, phrase: str
) -> None:
    mail = verification_mail(
        to="anna@example.com",
        name="Anna",
        locale=locale,
        public_url="https://learn.example.com",
        token="t",
        ttl_hours=48,
        app_name="EasyMusic",
        password_required=True,
    )
    assert mail.subject == subject and phrase in mail.text
    assert "https://learn.example.com/verify-email?token=t" in mail.text


def test_the_link_does_not_depend_on_a_trailing_slash() -> None:
    assert verification_link("http://h", "t") == verification_link("http://h/", "t")


def test_the_confirmation_mail_names_the_product_as_the_installation_does() -> None:
    mail = verification_mail(
        to="a@example.com",
        name="Anna",
        locale="ru",
        public_url="https://learn.example.com",
        token="t",
        ttl_hours=48,
        app_name="Solfeggio School",
    )
    assert mail.subject == "Подтвердите e-mail для Solfeggio School"
    assert "регистрацию в Solfeggio School" in mail.text
    assert "EasyMusic" not in mail.subject + mail.text
