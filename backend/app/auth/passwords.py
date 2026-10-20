"""What a password must be: long enough for the account it opens, and not one of
those tried first.

An account that manages others (root, an admin, a developer) opens more than its own
lessons, so its password is longer. Every password is refused when it is among the
most common ones or is the account's own address: those are guessed in minutes,
however well the hash is made.
"""

from __future__ import annotations

from app.core.authz import ROLE_ADMIN, ROLE_DEVELOPER, ROLE_ROOT
from app.core.errors import UnprocessableError

MIN_LENGTH = 8
STAFF_MIN_LENGTH = 12
MAX_LENGTH = 128
STAFF_ROLES = (ROLE_ROOT, ROLE_ADMIN, ROLE_DEVELOPER)

# The beginning of every list of leaked passwords, and what people make of the product.
_COMMON = frozenset(
    [
        "123456",
        "123456789",
        "12345678",
        "1234567890",
        "12345",
        "1234567",
        "password",
        "password1",
        "password123",
        "qwerty",
        "qwerty123",
        "qwertyuiop",
        "111111",
        "000000",
        "123123",
        "654321",
        "666666",
        "777777",
        "888888",
        "121212",
        "abc123",
        "abcd1234",
        "iloveyou",
        "admin",
        "admin123",
        "administrator",
        "root",
        "toor",
        "welcome",
        "welcome1",
        "letmein",
        "monkey",
        "dragon",
        "master",
        "sunshine",
        "princess",
        "football",
        "baseball",
        "superman",
        "batman",
        "trustno1",
        "passw0rd",
        "p@ssw0rd",
        "p@ssword",
        "1q2w3e4r",
        "1q2w3e4r5t",
        "1qaz2wsx",
        "zaq12wsx",
        "qazwsx",
        "asdfgh",
        "asdfghjkl",
        "zxcvbnm",
        "zxcvbnm123",
        "changeme",
        "change-me",
        "secret",
        "secret123",
        "test",
        "test123",
        "login",
        "hello",
        "hello123",
        "freedom",
        "whatever",
        "starwars",
        "pokemon",
        "michael",
        "jordan23",
        "killer",
        "computer",
        "internet",
        "samsung",
        "google",
        "mustang",
        "shadow",
        "ashley",
        "jennifer",
        "charlie",
        "йцукен",
        "йцукенгшщз",
        "пароль",
        "пароль123",
        "любовь",
        "привет",
        "qwerty1",
        "1111111111",
        "0987654321",
        "easymusic",
        "easymusic1",
        "easymusic123",
        "solfeggio",
        "music",
        "music123",
        "musician",
    ]
)


def problem_with(password: str, *, role: str, email: str) -> str | None:
    """Why this password cannot be used by this account, or None if it can."""
    if len(password) < (STAFF_MIN_LENGTH if role in STAFF_ROLES else MIN_LENGTH):
        return "password_too_short"
    if len(password) > MAX_LENGTH:
        return "password_too_long"
    lowered = password.lower()
    if lowered in _COMMON or lowered.rstrip("!.0123456789") in _COMMON:
        return "password_too_common"
    local = email.lower().partition("@")[0]
    if lowered in (email.lower(), local) or (len(local) >= 4 and lowered.startswith(local)):
        return "password_like_email"
    return None


def require_good(password: str, *, role: str, email: str) -> None:
    """Refuse, saying why, a password the account may not have."""
    problem = problem_with(password, role=role, email=email)
    if problem is None:
        return
    minimum = STAFF_MIN_LENGTH if role in STAFF_ROLES else MIN_LENGTH
    messages = {
        "password_too_short": f"the password must be at least {minimum} characters long",
        "password_too_long": f"the password may be at most {MAX_LENGTH} characters long",
        "password_too_common": "this password is among the first ones anybody tries",
        "password_like_email": "the password must not be the e-mail address",
    }
    raise UnprocessableError(messages[problem], code=problem, details={"min_length": minimum})
