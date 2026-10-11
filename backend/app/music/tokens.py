"""Music tokens: language-neutral references to musical terms inside texts and options.

A token is "<kind>:<value>", for example "note:C4", "interval:m3", "chord:maj",
"term:treble-clef". What a "term" names is defined by the glossary, not by music
theory, so only its spelling is checked here.
Texts embed them as {{interval:m3}}; the client renders the term in the reader's
language and preferred note-naming system.
"""

from __future__ import annotations

import re

from app.music.harmony import CHORD_QUALITIES, SCALES
from app.music.interval import Interval
from app.music.pitch import MusicError, Pitch, PitchClass
from app.music.rhythm import DURATIONS

TOKEN_PATTERN = r"^(note|interval|chord|scale|duration|term):[A-Za-z0-9#-]+$"
_TOKEN_RE = re.compile(TOKEN_PATTERN)
_TERM_ID_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
_EMBEDDED_RE = re.compile(r"\{\{\s*([a-z]+:[^}\s]+)\s*\}\}")


def validate_token(token: str) -> str:
    """Return the token unchanged, or raise MusicError if it names nothing real."""
    if not _TOKEN_RE.match(token):
        raise MusicError(f"invalid music token: {token!r}")
    kind, value = token.split(":", 1)
    if kind == "note":
        if value[-1].isdigit():
            Pitch.parse(value)
        else:
            PitchClass.parse(value)
    elif kind == "interval":
        Interval.parse(value)
    elif kind == "chord" and value not in CHORD_QUALITIES:
        raise MusicError(f"unknown chord quality in token: {token!r}")
    elif kind == "scale" and value not in SCALES:
        raise MusicError(f"unknown scale in token: {token!r}")
    elif kind == "duration" and value not in DURATIONS:
        raise MusicError(f"unknown duration in token: {token!r}")
    elif kind == "term" and not _TERM_ID_RE.match(value):
        raise MusicError(f"invalid term id in token: {token!r}")
    return token


def find_tokens(text: str) -> list[str]:
    """All {{kind:value}} tokens embedded in a text, in order of appearance."""
    return _EMBEDDED_RE.findall(text)
