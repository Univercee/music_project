"""The words of the server-side pages that are not content: the names of the hub, the
glossary and the help, and the descriptions written when content gives none.

And texts made readable without the application: music tokens ({{note:C4}}) named in
the language of the page, Markdown taken down to its words.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from app.content.models import Glossary, Term

# The languages of the interface and of the front page: frontend/src/shared/lib/locales.ts
# (see "Как добавить язык" in docs/content-authoring.md).
SITE_LOCALES: tuple[str, ...] = ("en", "ru", "zh")
DEFAULT_LOCALE = "en"

# What the share cards say a page's language is (og:locale).
OG_LOCALES = {"en": "en_US", "ru": "ru_RU", "zh": "zh_CN"}

_WORDS: dict[str, dict[str, str]] = {
    "en": {
        "hub.title": "Solfeggio and ear training courses",
        "hub.description": (
            "Free lessons of solfeggio, ear training and music theory, with exercises "
            "that check themselves."
        ),
        "glossary.title": "Glossary of music terms",
        "glossary.description": (
            "Music terms in plain words: intervals, chords, scales, note values and more."
        ),
        "help.title": "Help",
        "help.description": "How to learn with {app}: lessons, tests and progress.",
        "course.description": "The course “{title}”: theory and exercises. Lessons: {lessons}.",
        "course.lessons": "Lessons",
        "lesson.course": "Course",
        "lesson.practice": "Practice",
    },
    "ru": {
        "hub.title": "Курсы сольфеджио и развития слуха",
        "hub.description": (
            "Бесплатные уроки сольфеджио, развития слуха и музыкальной теории "
            "с упражнениями, которые проверяются сами."
        ),
        "glossary.title": "Справочник музыкальных терминов",
        "glossary.description": (
            "Музыкальные термины простыми словами: интервалы, аккорды, гаммы, "
            "длительности и другое."
        ),
        "help.title": "Справка",
        "help.description": "Как заниматься в {app}: уроки, тесты и прогресс.",
        "course.description": "Курс «{title}»: теория и упражнения. Уроков: {lessons}.",
        "course.lessons": "Уроки",
        "lesson.course": "Курс",
        "lesson.practice": "Практика",
    },
    "zh": {
        "hub.title": "视唱练耳与听力训练课程",
        "hub.description": "免费的视唱练耳、听力训练和乐理课程，练习自动批改。",
        "glossary.title": "音乐术语表",
        "glossary.description": "用简单的话解释音乐术语：音程、和弦、音阶、时值等。",
        "help.title": "帮助",
        "help.description": "如何使用 {app} 学习：课程、测验和进度。",
        "course.description": "课程《{title}》：理论与练习，共 {lessons} 课。",
        "course.lessons": "课程内容",
        "lesson.course": "课程",
        "lesson.practice": "练习",
    },
}


def site_locale(lang: str | None) -> str:
    """A language of the site for what was asked: itself, its base, or English."""
    if lang in SITE_LOCALES:
        return lang
    base = (lang or "").split("-")[0].lower()
    return base if base in SITE_LOCALES else DEFAULT_LOCALE


def word(locale: str, key: str, **values: object) -> str:
    text = _WORDS.get(locale, _WORDS[DEFAULT_LOCALE]).get(key) or _WORDS[DEFAULT_LOCALE][key]
    return text.format(**values) if values else text


# ----------------------------------------------------------------- readable texts

_TOKEN = re.compile(r"\{\{\s*([a-z]+):([^}\s]+)\s*\}\}")
_NOTE = re.compile(r"^([A-G])(##|bb|#|b)?(\d)?$")
_PLACEHOLDER = re.compile(r"\{(\w+)\}")


def _fill(pattern: str, values: dict[str, str]) -> str:
    return _PLACEHOLDER.sub(lambda match: values.get(match.group(1), match.group(0)), pattern)


def note_name(pitch: str, glossary: Glossary) -> str:
    """A note as the page's language names it by default: "C4" is "до первой октавы".
    The same as the application's formatter (frontend/src/music/i18n/format.ts)."""
    match = _NOTE.match(pitch)
    system = glossary.notes.get(glossary.default_naming)
    if match is None or system is None:
        return pitch
    letter: str = match.group(1)
    accidental: str | None = match.group(2)
    octave: str | None = match.group(3)
    names: dict[str, str] = {str(key): text for key, text in system.names.items()}
    signs: dict[str, str] = {str(key): text for key, text in system.accidentals.items()}
    name = names.get(letter, letter)
    if accidental:
        name = _fill(system.pattern, {"note": name, "acc": signs.get(accidental, accidental)})
    if octave is None:
        return name
    return _fill(
        glossary.octave_pattern,
        {"note": name, "number": octave, "octave": glossary.octaves.get(octave, octave)},
    )


def token_name(kind: str, value: str, glossary: Glossary | None) -> str:
    """What a music token says in words; its bare value where the glossary has no word."""
    if glossary is None:
        return value
    if kind == "note":
        return note_name(value, glossary)
    sections: dict[str, Mapping[str, Term]] = {
        "interval": glossary.intervals,
        "chord": glossary.chords,
        "scale": glossary.scales,
        "duration": glossary.durations,
        "term": glossary.terms,
    }
    term = sections.get(kind, {}).get(value)
    return term.name if term is not None else value


def with_words(text: str, glossary: Glossary | None) -> str:
    """Every {{kind:value}} of a text replaced by its words."""
    return _TOKEN.sub(lambda match: token_name(match.group(1), match.group(2), glossary), text)


_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
_EMPHASIS = re.compile(r"(\*\*|__|\*|_|`|~~)")
_HEADING = re.compile(r"^#{1,6}\s+")
_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_QUOTE = re.compile(r"^\s*>\s?")


def plain_inline(text: str) -> str:
    """A line of Markdown as words: links keep their text, emphasis loses its marks."""
    return _EMPHASIS.sub("", _LINK.sub(lambda match: match.group(1), text)).strip()


def blocks_of(markdown: str) -> list[tuple[str, str]]:
    """Markdown as (kind, words) pairs: "heading", "item" or "paragraph". Enough for a
    search engine to read what a lesson says; the application draws the real thing."""
    blocks: list[tuple[str, str]] = []
    paragraph: list[str] = []

    def close() -> None:
        if paragraph:
            words = plain_inline(" ".join(paragraph))
            if words:
                blocks.append(("paragraph", words))
            paragraph.clear()

    for raw in markdown.splitlines():
        line = _QUOTE.sub("", raw)
        if not line.strip() or line.strip().startswith("|---") or set(line.strip()) <= {"-", "*"}:
            close()
        elif _HEADING.match(line):
            close()
            blocks.append(("heading", plain_inline(_HEADING.sub("", line))))
        elif _ITEM.match(line):
            close()
            blocks.append(("item", plain_inline(_ITEM.sub("", line))))
        else:
            paragraph.append(line.strip().strip("|").replace("|", " "))
    close()
    return [(kind, words) for kind, words in blocks if words]


def summary(texts: list[str], limit: int = 160) -> str:
    """The first words of a text, for a description: whole words, at most `limit` signs."""
    joined = " ".join(" ".join(text.split()) for text in texts if text).strip()
    if len(joined) <= limit:
        return joined
    cut = joined[: limit - 1]
    return (cut.rsplit(" ", 1)[0] if " " in cut else cut).rstrip(",;:—–- ") + "…"
