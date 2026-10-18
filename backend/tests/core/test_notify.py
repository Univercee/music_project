"""The messages to the team's chat (app/core/notify.py), without Telegram itself."""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from typing import Any

import pytest

from app.core.config import Settings
from app.core.notify import (
    MAX_LENGTH,
    LogNotifier,
    NotifyError,
    TelegramNotifier,
    build_notifier,
    fit,
)

TOKEN = "123456:secret-token"


class Answer(io.BytesIO):
    def __enter__(self) -> Answer:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def telegram(
    monkeypatch: pytest.MonkeyPatch, answer: dict[str, Any] | Exception
) -> list[urllib.request.Request]:
    """Stand in for Telegram's API: keep the requests, give this answer."""
    asked: list[urllib.request.Request] = []

    def urlopen(request: urllib.request.Request, timeout: float) -> Answer:
        asked.append(request)
        if isinstance(answer, Exception):
            raise answer
        return Answer(json.dumps(answer).encode())

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    return asked


async def test_a_message_goes_to_the_chat_as_plain_text(monkeypatch: pytest.MonkeyPatch) -> None:
    asked = telegram(monkeypatch, {"ok": True})
    await TelegramNotifier(TOKEN, "-100500").send("*not bold* <b>nor this</b>")
    [request] = asked
    assert request.full_url == f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    body = json.loads(request.data)  # type: ignore[arg-type]
    # No parse_mode: what people write is never read as markup.
    assert body == {
        "chat_id": "-100500",
        "text": "*not bold* <b>nor this</b>",
        "disable_web_page_preview": True,
    }


async def test_a_long_message_is_cut_to_what_telegram_takes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked = telegram(monkeypatch, {"ok": True})
    await TelegramNotifier(TOKEN, "1").send("x" * 5000)
    text = json.loads(asked[0].data)["text"]  # type: ignore[arg-type]
    assert len(text) == MAX_LENGTH and text.endswith("…")
    assert fit("short") == "short"


@pytest.mark.parametrize(
    "answer",
    [
        {"ok": False, "description": "Bad Request: chat not found"},
        urllib.error.URLError("no route to host"),
        TimeoutError("timed out"),
    ],
)
async def test_a_refusal_or_no_answer_is_an_error_that_does_not_show_the_token(
    monkeypatch: pytest.MonkeyPatch, answer: dict[str, Any] | Exception
) -> None:
    telegram(monkeypatch, answer)
    with pytest.raises(NotifyError) as raised:
        await TelegramNotifier(TOKEN, "1").send("hello")
    assert TOKEN not in str(raised.value)


def test_without_a_bot_and_a_chat_the_messages_go_to_the_log() -> None:
    settings = Settings(secret_key="x" * 40)
    assert isinstance(build_notifier(settings), LogNotifier)
    half = settings.model_copy(update={"telegram_bot_token": TOKEN})
    assert isinstance(build_notifier(half), LogNotifier)
    whole = half.model_copy(update={"telegram_chat_id": "1"})
    assert isinstance(build_notifier(whole), TelegramNotifier)
