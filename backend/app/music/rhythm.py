"""Rhythm arithmetic. Lengths and positions are exact fractions of a quarter note."""

from __future__ import annotations

import re
from collections.abc import Sequence
from fractions import Fraction
from typing import Protocol

from app.music.pitch import MusicError

DURATIONS: dict[str, Fraction] = {
    "w": Fraction(4),
    "h": Fraction(2),
    "q": Fraction(1),
    "8": Fraction(1, 2),
    "16": Fraction(1, 4),
}

TIME_PATTERN = r"^([1-9]|1[0-2])/(2|4|8)$"
_TIME_RE = re.compile(TIME_PATTERN)

# A rhythm cell is a short figure written as dash-separated values: "q", "8-8", "q.-8", "qr".
CELL_PATTERN = r"^(w|h|q|8|16)\.?r?(-(w|h|q|8|16)\.?r?)*$"
_CELL_VALUE_RE = re.compile(r"^(w|h|q|8|16)(\.?)(r?)$")


class RhythmLike(Protocol):
    """Anything with a duration token, dot count and rest flag (see notation.RhythmValue)."""

    @property
    def dur(self) -> str: ...
    @property
    def dots(self) -> int: ...
    @property
    def rest(self) -> bool: ...


def duration_beats(dur: str, dots: int = 0) -> Fraction:
    """Length in quarter notes; each dot adds half of the previous value."""
    if dur not in DURATIONS or not 0 <= dots <= 2:
        raise MusicError(f"invalid duration: {dur!r} dots={dots}")
    return DURATIONS[dur] * (2 - Fraction(1, 2**dots))


def measure_beats(time: str) -> Fraction:
    """Length of one measure in quarter notes: "3/4" -> 3, "6/8" -> 3."""
    match = _TIME_RE.match(time)
    if not match:
        raise MusicError(f"invalid time signature: {time!r}")
    return Fraction(int(match[1]) * 4, int(match[2]))


def beat_length(time: str) -> Fraction:
    """Length of one metronome beat in quarter notes: "4/4" -> 1, "6/8" -> 1/2."""
    match = _TIME_RE.match(time)
    if not match:
        raise MusicError(f"invalid time signature: {time!r}")
    return Fraction(4, int(match[2]))


def total_beats(pattern: Sequence[RhythmLike]) -> Fraction:
    return sum((duration_beats(v.dur, v.dots) for v in pattern), Fraction(0))


def onset_positions(pattern: Sequence[RhythmLike]) -> list[Fraction]:
    """Start positions (in quarter notes) of every sounding value; rests only advance time."""
    position = Fraction(0)
    onsets: list[Fraction] = []
    for value in pattern:
        if not value.rest:
            onsets.append(position)
        position += duration_beats(value.dur, value.dots)
    return onsets


def beats_to_ms(beats: Fraction | float, tempo: int) -> float:
    """Convert quarter-note beats to milliseconds at `tempo` quarter notes per minute."""
    return float(beats) * 60_000 / tempo


def split_measures[T: RhythmLike](pattern: Sequence[T], time: str) -> list[list[T]]:
    """Cut a flat pattern into whole measures; values may not cross a bar line."""
    size = measure_beats(time)
    measures: list[list[T]] = [[]]
    filled = Fraction(0)
    for value in pattern:
        if filled == size:
            measures.append([])
            filled = Fraction(0)
        filled += duration_beats(value.dur, value.dots)
        if filled > size:
            raise MusicError(f"a value crosses the bar line in {time}")
        measures[-1].append(value)
    if filled != size:
        raise MusicError(f"pattern does not fill whole measures of {time}")
    return measures


def parse_cell(cell: str) -> list[tuple[str, int, bool]]:
    """Parse a rhythm cell into (dur, dots, rest) triples: "q.-8" -> [("q", 1, False), ...]."""
    values: list[tuple[str, int, bool]] = []
    for token in cell.split("-"):
        match = _CELL_VALUE_RE.match(token)
        if not match:
            raise MusicError(f"invalid rhythm cell: {cell!r}")
        values.append((match[1], len(match[2]), bool(match[3])))
    return values
