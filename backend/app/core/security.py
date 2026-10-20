"""Password hashing and token primitives. No database access here."""

from __future__ import annotations

import asyncio
import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.core.config import Settings
from app.core.errors import UnauthorizedError

_ALGORITHM = "HS256"
_password_hash = PasswordHash.recommended()  # argon2id


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return _password_hash.verify(password, hashed)


async def hash_password_async(password: str) -> str:
    """`hash_password` in a worker thread: Argon2 takes tens of milliseconds of CPU
    by design, and on the event loop every other request would wait for it."""
    return await asyncio.to_thread(hash_password, password)


async def verify_password_async(password: str, hashed: str) -> bool:
    return await asyncio.to_thread(verify_password, password, hashed)


def create_access_token(user_id: uuid.UUID, settings: Settings) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_ttl_minutes),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=_ALGORITHM)


def decode_access_token(token: str, settings: Settings) -> uuid.UUID:
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[_ALGORITHM])
        if "use" in payload:
            # A token made for something else (see `create_dev_token`) opens nothing here.
            raise ValueError("not an access token")
        return uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise UnauthorizedError("invalid or expired access token", code="invalid_token") from exc


_DEV_USE = "dev"


def create_dev_token(user_id: uuid.UUID, settings: Settings) -> str:
    """What the gateway is shown for the tools at dev. (see auth/router.py): it says
    who asked, and is good for that one use and for a working day."""
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "use": _DEV_USE,
        "iat": now,
        "exp": now + timedelta(hours=settings.dev_session_hours),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=_ALGORITHM)


def decode_dev_token(token: str, settings: Settings) -> uuid.UUID:
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[_ALGORITHM])
        if payload.get("use") != _DEV_USE:
            raise ValueError("not a token for the tools")
        return uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise UnauthorizedError("no session for the tools", code="invalid_token") from exc


_CONFIRMED_USE = "confirmed"
# How long a password typed again (and the code of a second factor) counts for changes
# to other accounts: long enough for a few of them, too short to be worth stealing.
CONFIRMED_MINUTES = 5


def create_confirmed_token(user_id: uuid.UUID, settings: Settings) -> str:
    """That the account confirmed it is itself a moment ago (auth/access_router.py)."""
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "use": _CONFIRMED_USE,
        "iat": now,
        "exp": now + timedelta(minutes=CONFIRMED_MINUTES),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=_ALGORITHM)


def confirmed_by(token: str, settings: Settings) -> uuid.UUID | None:
    """Whose recent confirmation the token is, or None if it is none, or old."""
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[_ALGORITHM])
        if payload.get("use") != _CONFIRMED_USE:
            return None
        return uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    """Refresh tokens are high-entropy random strings, so a fast hash is sufficient."""
    return hashlib.sha256(token.encode()).hexdigest()
