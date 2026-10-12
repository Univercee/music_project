"""Names for addresses, made from what people wrote.

Nobody types an identifier: the address of an account comes from its name, and the
address of a course, topic or lesson from its title. `slugify` turns a text into
the part of an address ("Основы сольфеджио" -> "osnovy-solfedzhio"), and
`unique_slug` makes it differ from the ones already taken where it must.

Pure functions: who checks what is taken, and where, is for the callers.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection

# What a slug looks like, here and in content documents (see core.schema.SLUG_PATTERN).
_SEPARATORS = re.compile(r"[^a-z0-9]+")

# Russian, by the common passport-like scheme, plus the letters Ukrainian and
# Belarusian add. Other scripts (Chinese, for one) have no letter-for-letter
# rendering: a text in them alone falls back to the name of the kind of thing.
_CYRILLIC = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu",
    "я": "ya", "і": "i", "ї": "yi", "є": "ye", "ґ": "g", "ў": "u",
}  # fmt: skip


def slugify(text: str, *, fallback: str, max_length: int = 48) -> str:
    """Lower-case Latin letters and digits, in words joined by hyphens.

    `fallback` is used when nothing of the text survives (it was empty, or written
    in a script that is not transliterated here).
    """
    lowered = unicodedata.normalize("NFKC", text).lower()
    latin = "".join(_CYRILLIC.get(char, char) for char in lowered)
    # Accents go, their letters stay: "é" -> "e".
    plain = unicodedata.normalize("NFKD", latin).encode("ascii", "ignore").decode()
    slug = _SEPARATORS.sub("-", plain).strip("-")
    if len(slug) > max_length:
        # Cut at a word where there is one, so the address does not end mid-word.
        cut = slug[:max_length]
        slug = (cut.rsplit("-", 1)[0] if "-" in cut[max_length // 2 :] else cut).strip("-")
    return slug or fallback


def unique_slug(base: str, taken: Collection[str], *, max_length: int = 64) -> str:
    """`base`, or `base-2`, `base-3`, ...: the first that is not taken."""
    if base not in taken:
        return base
    number = 2
    while True:
        suffix = f"-{number}"
        candidate = base[: max_length - len(suffix)].rstrip("-") + suffix
        if candidate not in taken:
            return candidate
        number += 1
