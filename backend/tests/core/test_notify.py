"""The messages to the team's chat (app/core/notify.py), without Telegram itself."""

from __future__ import annotations

import base64
import io
import json
import socketserver
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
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
    proxied = whole.model_copy(update={"telegram_proxy_url": "http://u:p@proxy.example:3128"})
    notifier = build_notifier(proxied)
    assert isinstance(notifier, TelegramNotifier)
    assert notifier.via == " through the proxy proxy.example:3128"


class Proxy(socketserver.ThreadingTCPServer):
    """An HTTP proxy that refuses every tunnel, and keeps what it was asked."""

    daemon_threads = True

    def __init__(self) -> None:
        self.asked: list[list[str]] = []
        super().__init__(("127.0.0.1", 0), Refusal)


class Refusal(socketserver.StreamRequestHandler):
    server: Proxy

    def handle(self) -> None:
        lines = []
        while line := self.rfile.readline().decode().rstrip("\r\n"):
            lines.append(line)
        self.server.asked.append(lines)
        self.wfile.write(b"HTTP/1.1 407 Proxy Authentication Required\r\nContent-Length: 0\r\n\r\n")


@pytest.fixture
def proxy() -> Iterator[Proxy]:
    server = Proxy()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


async def test_through_a_proxy_telegram_is_reached_in_a_tunnel_the_proxy_cannot_read(
    proxy: Proxy,
) -> None:
    host, port = proxy.server_address[:2]
    # The password as a URL spells it: "/" percent-encoded.
    notifier = TelegramNotifier(TOKEN, "1", proxy=f"http://easymusic:s3cret%2Fword@{host}:{port}")
    with pytest.raises(NotifyError) as raised:
        await notifier.verify()
    [asked] = proxy.asked
    # A tunnel to Telegram: the token goes inside it, the proxy never reads it.
    assert asked[0] == "CONNECT api.telegram.org:443 HTTP/1.1"
    assert TOKEN not in "\n".join(asked)
    credentials = base64.b64encode(b"easymusic:s3cret/word").decode()
    assert f"Proxy-Authorization: Basic {credentials}" in asked
    # What is said names the proxy and its answer: not its password, nor the token.
    said = str(raised.value)
    assert f"through the proxy {host}:{port}" in said and "407" in said
    assert "s3cret" not in said and TOKEN not in said


async def test_a_message_the_proxy_refuses_is_a_failure(proxy: Proxy) -> None:
    host, port = proxy.server_address[:2]
    notifier = TelegramNotifier(TOKEN, "1", proxy=f"http://u:p@{host}:{port}")
    with pytest.raises(NotifyError, match="through the proxy"):
        await notifier.send("hello")
    assert proxy.asked[0][0] == "CONNECT api.telegram.org:443 HTTP/1.1"


@pytest.mark.parametrize(
    "address",
    [
        # Python asks only plain HTTP proxies for a tunnel.
        "socks5://u:s3cret@proxy.example:1080",
        "https://u:s3cret@proxy.example:3128",
        "http://u:s3cret@proxy.example",
        "http://u:s3cret@proxy.example:port",
        "u:s3cret@proxy.example:3128",
    ],
)
async def test_a_proxy_that_cannot_be_used_is_said_so_without_its_password(
    monkeypatch: pytest.MonkeyPatch, address: str
) -> None:
    asked = telegram(monkeypatch, {"ok": True})
    notifier = TelegramNotifier(TOKEN, "1", proxy=address)
    with pytest.raises(NotifyError, match="TG_PROXY_URL is not http://") as raised:
        await notifier.verify()
    # Nor straight to Telegram, past the proxy that was asked for.
    assert asked == []
    assert "s3cret" not in str(raised.value)
