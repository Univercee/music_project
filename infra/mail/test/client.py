"""What infra/mail/test.sh does from inside the test stack (docker-compose.mail-test.yml).

    python3 client.py send FROM TO [HOST] [BODY]   send a message (to `mail`, unless said)
    python3 client.py count             how many messages the next hop (Mailpit) has
    python3 client.py verify RECORD     check the DKIM signature of the newest one
    python3 client.py metrics           what the mail container tells Prometheus

And of the receiving one (`inbox`), as a mail client does:

    python3 client.py read USER PASSWORD             what its mailbox holds, over IMAP with TLS:
                                                     inbox=N junk=M, and the subjects
    python3 client.py submit USER PASSWORD FROM TO   send through port 587, signed in

Prints one word or number for the shell to compare; exits 1 on what it was not asked.
"""

import imaplib
import json
import smtplib
import ssl
import sys
import urllib.request
from email import message_from_bytes
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

MAILPIT = "http://mailpit:8025/api/v1"


# The test's own certificate: no authority vouches for it.
UNCHECKED = ssl.create_default_context()
UNCHECKED.check_hostname = False
UNCHECKED.verify_mode = ssl.CERT_NONE


def compose(sender: str, to: str, body: str = "") -> EmailMessage:
    message = EmailMessage()
    message["From"] = f"EasyMusic <{sender}>"
    message["To"] = to
    message["Subject"] = body[:40] if body else "Confirm your address"
    message["Date"] = formatdate(localtime=False, usegmt=True)
    message["Message-ID"] = make_msgid(domain=sender.split("@")[1])
    message.set_content(body or "Open the link to confirm your address.")
    return message


def send(sender: str, to: str, host: str = "mail", body: str = "") -> None:
    try:
        # postscreen, in front of the receiving one, makes a newcomer wait a few seconds.
        with smtplib.SMTP(host, 25, timeout=30) as server:
            server.send_message(compose(sender, to, body))
    except smtplib.SMTPException as refused:
        print("refused", refused.__class__.__name__)
        return
    print("sent")


def read(user: str, password: str) -> None:
    try:
        with imaplib.IMAP4_SSL("inbox", 993, ssl_context=UNCHECKED, timeout=15) as mailbox:
            mailbox.login(user, password)
            counts, subjects = [], []
            for folder in ("INBOX", "Junk"):
                mailbox.select(folder, readonly=True)
                _, found = mailbox.search(None, "ALL")
                numbers = found[0].split()
                counts.append(f"{folder.lower()}={len(numbers)}")
                for number in numbers:
                    _, data = mailbox.fetch(number, "(BODY.PEEK[HEADER.FIELDS (SUBJECT)])")
                    header = data[0][1].decode().strip()  # type: ignore[index, union-attr]
                    subjects.append(f"{folder.lower()}: {header.removeprefix('Subject: ')}")
    except imaplib.IMAP4.error as refused:
        print("refused", str(refused)[:60])
        return
    print(" ".join(counts))
    print("\n".join(subjects))


def submit(user: str, password: str, sender: str, to: str) -> None:
    try:
        with smtplib.SMTP("inbox", 587, timeout=30) as server:
            server.starttls(context=UNCHECKED)
            if password:
                server.login(user, password)
            server.send_message(compose(sender, to))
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
    elif command == "read":
        read(*arguments)
    elif command == "submit":
        submit(*arguments)
    else:
        sys.exit(f"unknown command {command}")
