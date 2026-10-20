"""The second factor: a code from an authenticator app (TOTP, RFC 6238).

Accounts that manage others (root, admins, developers) need one: a password that
leaks, with the database or from a phishing page, is then not enough to act as them.
The authenticator holds a secret shown once, when the factor is set up; the server
keeps it sealed with a key of the installation (APP_SECOND_FACTOR_KEY), so a copy of
the database alone does not give the codes away. Ten recovery codes, each good once,
open the account when the phone is lost; only their hashes are kept. A factor that
nobody can use any more is reset from the server (`scripts.roles reset-second-factor`).

Only the standard library: HMAC-SHA1 for the codes, as every authenticator expects,
and an encrypt-then-MAC seal built from HMAC-SHA256 for the secret.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote, urlencode

DIGITS = 6
PERIOD = 30
# A code is taken from the step before and the one after too: clocks drift.
DRIFT_STEPS = 1
RECOVERY_CODES = 10


class SealError(Exception):
    """The sealed secret was not made with this key, or was changed."""


def new_secret() -> str:
    """A secret for an authenticator, in the base32 it is typed in as."""
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _key(secret: str) -> bytes:
    padded = secret.upper() + "=" * (-len(secret) % 8)
    return base64.b32decode(padded)


def code_at(secret: str, step: int) -> str:
    digest = hmac.new(_key(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(number % 10**DIGITS).zfill(DIGITS)


def step_of(moment: float | None = None) -> int:
    return int((time.time() if moment is None else moment) // PERIOD)


def matching_step(secret: str, code: str, moment: float | None = None) -> int | None:
    """The time step whose code this is, near now; None if it is none of them."""
    code = code.strip().replace(" ", "")
    if len(code) != DIGITS or not code.isdigit():
        return None
    now = step_of(moment)
    for step in range(now - DRIFT_STEPS, now + DRIFT_STEPS + 1):
        if hmac.compare_digest(code_at(secret, step), code):
            return step
    return None


def provisioning_uri(secret: str, account: str, issuer: str) -> str:
    """What an authenticator reads (from a QR code, or opened on the phone)."""
    label = quote(f"{issuer}:{account}")
    query = urlencode({"secret": secret, "issuer": issuer, "digits": DIGITS, "period": PERIOD})
    return f"otpauth://totp/{label}?{query}"


# ---------------------------------------------------------------------- recovery codes


def new_recovery_codes() -> list[str]:
    """Ten codes like 4f9k-2m7q: easy to write down, too many to guess."""
    alphabet = "23456789abcdefghjkmnpqrstuvwxyz"
    return [
        "-".join("".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(2))
        for _ in range(RECOVERY_CODES)
    ]


def hash_recovery_code(code: str) -> str:
    return hashlib.sha256(code.strip().lower().replace(" ", "").encode()).hexdigest()


# -------------------------------------------------------------------------- the seal


def _subkey(master: str, purpose: bytes) -> bytes:
    return hmac.new(master.encode(), b"easymusic second factor " + purpose, hashlib.sha256).digest()


def _stream(key: bytes, nonce: bytes, length: int) -> bytes:
    blocks = (length + 31) // 32
    return b"".join(
        hmac.new(key, nonce + struct.pack(">I", counter), hashlib.sha256).digest()
        for counter in range(blocks)
    )[:length]


def seal(secret: str, master: str) -> str:
    """The secret encrypted and authenticated with the installation's key."""
    nonce = secrets.token_bytes(16)
    plain = secret.encode()
    cipher = bytes(
        a ^ b
        for a, b in zip(plain, _stream(_subkey(master, b"enc"), nonce, len(plain)), strict=True)
    )
    tag = hmac.new(_subkey(master, b"mac"), nonce + cipher, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(nonce + cipher + tag).decode()


def unseal(sealed: str, master: str) -> str:
    raw = base64.urlsafe_b64decode(sealed.encode())
    nonce, cipher, tag = raw[:16], raw[16:-32], raw[-32:]
    expected = hmac.new(_subkey(master, b"mac"), nonce + cipher, hashlib.sha256).digest()
    if len(raw) < 48 or not hmac.compare_digest(tag, expected):
        raise SealError("the second factor was sealed with another key")
    stream = _stream(_subkey(master, b"enc"), nonce, len(cipher))
    return bytes(a ^ b for a, b in zip(cipher, stream, strict=True)).decode()
