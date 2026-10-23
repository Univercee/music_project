"""What the blocked server does in the test (infra/telegram-test/test.sh); each command
prints what the test compares.

    client.py notify verify|send [TEXT]       the backend's own notifier (app/core/notify.py),
                                              through TG_PROXY_URL: prints ok, or FAIL and why
    client.py alert NAME SUMMARY              raise a critical alert in Alertmanager
    client.py mails                           the mails Mailpit received: recipients, subject
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import urllib.request


def notify(what: str, text: str = "") -> None:
    from app.core.notify import NotifyError, TelegramNotifier

    notifier = TelegramNotifier(
        os.environ["TG_BOT_TOKEN"],
        os.environ["TG_BOT_ADMIN_ID"],
        timeout=5,
        proxy=os.environ.get("TG_PROXY_URL", ""),
    )
    try:
        asyncio.run(notifier.verify() if what == "verify" else notifier.send(text))
    except NotifyError as exc:
        print(f"FAIL {exc}")
    else:
        print("ok")


def alert(name: str, summary: str) -> None:
    body = [
        {
            "labels": {"alertname": name, "severity": "critical"},
            "annotations": {"summary": summary, "description": "Delivery works."},
        }
    ]
    request = urllib.request.Request(
        "http://alertmanager:9093/api/v2/alerts",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        print(response.status)


def mails() -> None:
    with urllib.request.urlopen("http://mailpit:8025/api/v1/messages", timeout=10) as response:
        for message in json.load(response)["messages"]:
            to = ",".join(address["Address"] for address in message["To"])
            print(f"{to} {message['Subject']}")


if __name__ == "__main__":
    {"notify": notify, "alert": alert, "mails": mails}[sys.argv[1]](*sys.argv[2:])
