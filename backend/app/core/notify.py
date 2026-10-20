"""Messages to the people who run the installation: a Telegram chat.

What somebody reports through the application (feedback/) is sent here, once it is
stored: the message is a copy, the database keeps the original. A chat is a bot of
@BotFather and the numeric id of a chat it may write to; the same two that the
alerts of monitoring use (TG_BOT_TOKEN, TG_BOT_ADMIN_ID; docs/operations.md).

Plain text only: what people write is never read as markup.
"""

from __future__ import annotations

import asyncio
import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from typing import Protocol

from app.core import metrics
from app.core.config import Settings

logger = logging.getLogger(__name__)

# Telegram refuses a message longer than this.
MAX_LENGTH = 4096


class NotifyError(Exception):
    """The message did not reach the chat."""


class Notifier(Protocol):
    async def send(self, text: str) -> None:
        """Deliver `text`, or raise NotifyError."""


def fit(text: str) -> str:
    """The text, cut to what one message may hold, with a mark that it was cut."""
    return text if len(text) <= MAX_LENGTH else text[: MAX_LENGTH - 1] + "…"


class TelegramNotifier:
    def __init__(self, token: str, chat_id: str, timeout: float = 10) -> None:
        self._api = f"https://api.telegram.org/bot{token}"
        self._url = f"{self._api}/sendMessage"
        self._chat_id = chat_id
        self._timeout = timeout

    def _deliver(self, text: str) -> None:
        body = json.dumps(
            {"chat_id": self._chat_id, "text": fit(text), "disable_web_page_preview": True}
        ).encode()
        request = urllib.request.Request(
            self._url, data=body, headers={"Content-Type": "application/json"}, method="POST"
        )
        with urllib.request.urlopen(request, timeout=self._timeout) as response:
            answer = json.load(response)
        if not answer.get("ok"):
            raise NotifyError(f"Telegram refused the message: {answer.get('description')}")

    def _verify(self) -> None:
        query = urllib.parse.urlencode({"chat_id": self._chat_id})
        with urllib.request.urlopen(
            f"{self._api}/getChat?{query}", timeout=self._timeout
        ) as response:
            answer = json.load(response)
        if not answer.get("ok"):
            raise NotifyError(f"Telegram does not know the chat: {answer.get('description')}")

    async def verify(self) -> None:
        """Whether messages would reach the chat: the bot's token is valid and the bot
        sees the chat. Nothing is written to it. Raises NotifyError."""
        try:
            await asyncio.to_thread(self._verify)
        except (OSError, ValueError, NotifyError) as exc:
            # Not the address: it holds the bot's token.
            raise NotifyError(f"Telegram cannot be reached as the bot: {exc}") from None

    async def send(self, text: str) -> None:
        try:
            # urllib blocks; the event loop must not wait for Telegram.
            await asyncio.to_thread(self._deliver, text)
        except (OSError, ValueError, NotifyError) as exc:
            metrics.NOTIFICATIONS.labels("failed").inc()
            # Not the address: it holds the bot's token.
            raise NotifyError(f"could not send the message to Telegram: {exc}") from None
        metrics.NOTIFICATIONS.labels("ok").inc()


class LogNotifier:
    """No chat is configured: the message goes to the log, and the database keeps it."""

    async def send(self, text: str) -> None:
        logger.warning("no Telegram chat configured (TG_BOT_TOKEN, TG_BOT_ADMIN_ID):\n%s", text)


class MemoryNotifier:
    """Keeps what was sent, for tests; `failing` makes every send fail."""

    def __init__(self) -> None:
        self.sent: list[str] = []
        self.failing = False

    async def send(self, text: str) -> None:
        if self.failing:
            raise NotifyError("the chat is away")
        self.sent.append(text)


def build_notifier(settings: Settings) -> Notifier:
    if settings.telegram_bot_token and settings.telegram_chat_id:
        return TelegramNotifier(settings.telegram_bot_token, settings.telegram_chat_id)
    return LogNotifier()
