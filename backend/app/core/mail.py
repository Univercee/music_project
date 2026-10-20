"""Outgoing e-mail behind a port.

The application says what to send; an adapter decides how. Any SMTP server works
with `SmtpMailer` (Google's is only a matter of settings), tests use
`MemoryMailer`, and an installation without a mail server configured falls back
to `LogMailer`, which writes the message to the log instead of losing it.
"""

from __future__ import annotations

import asyncio
import logging
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr
from typing import Protocol

from app.core import metrics
from app.core.config import Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Mail:
    to: str
    subject: str
    text: str


class MailError(Exception):
    """The message could not be handed to the mail server."""


class Mailer(Protocol):
    async def send(self, mail: Mail) -> None:
        """Deliver one message, or raise MailError."""


class SmtpMailer:
    """Sends through an SMTP server, upgrading the connection with STARTTLS."""

    def __init__(self, settings: Settings) -> None:
        self._host = settings.smtp_host
        self._port = settings.smtp_port
        self._username = settings.smtp_username
        self._password = settings.smtp_password
        self._starttls = settings.smtp_starttls
        self._sender = settings.mail_from or settings.smtp_username
        self._timeout = settings.smtp_timeout_seconds

    def message(self, mail: Mail) -> EmailMessage:
        """The message as it is sent. Besides who, to whom and what: when, an id of the
        sender's own domain (receivers trust a message less without the two), and that
        nobody wrote it by hand, so that out-of-office replies are not sent back to it."""
        message = EmailMessage()
        message["From"] = self._sender
        message["To"] = mail.to
        message["Subject"] = mail.subject
        message["Date"] = formatdate(usegmt=True)
        domain = parseaddr(self._sender)[1].rpartition("@")[2] or None
        message["Message-ID"] = make_msgid(domain=domain)
        message["Auto-Submitted"] = "auto-generated"
        message.set_content(mail.text)
        return message

    def _connect(self) -> smtplib.SMTP:
        server = smtplib.SMTP(self._host, self._port, timeout=self._timeout)
        try:
            if self._starttls:
                server.starttls(context=ssl.create_default_context())
            if self._username:
                server.login(self._username, self._password)
        except BaseException:
            server.close()
            raise
        return server

    def _deliver(self, mail: Mail) -> None:
        message = self.message(mail)
        with self._connect() as server:
            server.send_message(message)

    def _verify(self) -> None:
        with self._connect() as server:
            server.ehlo_or_helo_if_needed()
            code, answer = server.noop()
            if code != 250:
                raise smtplib.SMTPResponseException(code, answer)

    async def verify(self) -> None:
        """Whether the server would take mail: it is reached, the connection is encrypted
        and the account signed in as for sending, and the server answers; nothing is sent.
        Raises MailError."""
        try:
            await asyncio.to_thread(self._verify)
        except (OSError, smtplib.SMTPException) as exc:
            raise MailError(
                f"the mail server {self._host}:{self._port} does not answer: {exc}"
            ) from exc

    async def send(self, mail: Mail) -> None:
        try:
            # smtplib blocks; the event loop must not wait for a mail server.
            await asyncio.to_thread(self._deliver, mail)
        except (OSError, smtplib.SMTPException) as exc:
            metrics.MAIL_SENT.labels("failed").inc()
            raise MailError(f"could not send mail through {self._host}: {exc}") from exc
        metrics.MAIL_SENT.labels("ok").inc()
        logger.info("mail sent", extra={"to": mail.to, "subject": mail.subject})


class LogMailer:
    """No mail server is configured: the message goes to the log, for development."""

    async def send(self, mail: Mail) -> None:
        logger.warning(
            "no SMTP server configured (APP_SMTP_HOST); mail to %s not sent:\n%s\n\n%s",
            mail.to,
            mail.subject,
            mail.text,
        )


class MemoryMailer:
    """Keeps what was sent, for tests."""

    def __init__(self) -> None:
        self.outbox: list[Mail] = []

    async def send(self, mail: Mail) -> None:
        self.outbox.append(mail)

    def last_to(self, address: str) -> Mail:
        for mail in reversed(self.outbox):
            if mail.to == address.lower():
                return mail
        raise LookupError(f"no mail was sent to {address}")


def build_mailer(settings: Settings) -> Mailer:
    return SmtpMailer(settings) if settings.smtp_host else LogMailer()
