"""What infra/mail/test.sh does from inside the test stack (docker-compose.mail-test.yml).

    python3 client.py send FROM TO      send a message through the mail container
    python3 client.py count             how many messages the next hop (Mailpit) has
    python3 client.py verify RECORD     check the DKIM signature of the newest one
    python3 client.py metrics           what the mail container tells Prometheus

Prints one word or number for the shell to compare; exits 1 on what it was not asked.
"""

import json
import smtplib
import sys
import urllib.request
from email import message_from_bytes
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

MAILPIT = "http://mailpit:8025/api/v1"


def send(sender: str, to: str) -> None:
    message = EmailMessage()
    message["From"] = f"EasyMusic <{sender}>"
    message["To"] = to
    message["Subject"] = "Confirm your address"
    message["Date"] = formatdate(localtime=False, usegmt=True)
    message["Message-ID"] = make_msgid(domain=sender.split("@")[1])
    message.set_content("Open the link to confirm your address.")
    try:
        with smtplib.SMTP("mail", 25, timeout=15) as server:
            server.send_message(message)
    except smtplib.SMTPException as refused:
        print("refused", refused.__class__.__name__)
        return
    print("sent")


def messages() -> list[dict[str, object]]:
    with urllib.request.urlopen(f"{MAILPIT}/messages", timeout=5) as answer:
        found: list[dict[str, object]] = json.load(answer)["messages"]
        return found


def verify(record: str) -> None:
    import dkim  # installed by test.sh into this container only

    newest = messages()[0]
    with urllib.request.urlopen(f"{MAILPIT}/message/{newest['ID']}/raw", timeout=5) as answer:
        raw = answer.read()
    # The header is folded over several lines: read it whole.
    signature = " ".join(str(message_from_bytes(raw).get("DKIM-Signature", "")).split())
    if "d=easymusic.test" not in signature or "s=mail" not in signature:
        print("unsigned")
        return
    # The public key is the record the container printed, not one looked up in DNS.
    valid = dkim.verify(raw, dnsfunc=lambda name, timeout=5: record.encode())
    print("valid" if valid else "invalid")


def metrics() -> None:
    with urllib.request.urlopen("http://mail:9000/metrics", timeout=5) as answer:
        print(answer.read().decode())


if __name__ == "__main__":
    command, *arguments = sys.argv[1:]
    if command == "send":
        send(*arguments)
    elif command == "count":
        try:
            print(len(messages()))
        except OSError:
            print("unreachable")
    elif command == "verify":
        verify(arguments[0])
    elif command == "metrics":
        metrics()
    else:
        sys.exit(f"unknown command {command}")
