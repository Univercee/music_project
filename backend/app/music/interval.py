"""Intervals with correct spelling arithmetic: staff steps and semitones are tracked separately."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.music.pitch import MusicError, Pitch

INTERVAL_PATTERN = r"^(P|M|m|A|d)([1-9]|1[0-5])$"
_INTERVAL_RE = re.compile(INTERVAL_PATTERN)

# Semitones of the major/perfect interval for each simple interval number 1..7.
_MAJOR_SEMITONES = (0, 2, 4, 5, 7, 9, 11)
# Unison, fourth and fifth (and their octave compounds) are "perfect" intervals.
_PERFECT_STEPS = frozenset({0, 3, 4})
_PERFECT_OFFSETS = {"d": -1, "P": 0, "A": 1}
_MAJOR_OFFSETS = {"d": -2, "m": -1, "M": 0, "A": 1}


@dataclass(frozen=True, slots=True)
class Interval:
    """An interval such as m3, P5 or A4. `number` counts staff positions, 1 = unison."""

    quality: str
    number: int

    def __post_init__(self) -> None:
        if self.number < 1 or self.quality not in self._offsets():
            raise MusicError(f"invalid interval: {self.quality}{self.number}")
        if self.semitones < 0:
            raise MusicError(f"interval has no ascending form: {self}")

    @classmethod
    def parse(cls, text: str) -> Interval:
        match = _INTERVAL_RE.match(text)
        if not match:
            raise MusicError(f"invalid interval: {text!r}")
        return cls(match[1], int(match[2]))

    def _offsets(self) -> dict[str, int]:
        return _PERFECT_OFFSETS if self.steps % 7 in _PERFECT_STEPS else _MAJOR_OFFSETS

    @property
    def steps(self) -> int:
        """Staff steps spanned: a third spans 2 steps."""
        return self.number - 1

    @property
    def semitones(self) -> int:
        octaves, simple = divmod(self.steps, 7)
        return 12 * octaves + _MAJOR_SEMITONES[simple] + self._offsets()[self.quality]

    def __str__(self) -> str:
        return f"{self.quality}{self.number}"


def transpose(pitch: Pitch, interval: Interval, direction: int = 1) -> Pitch:
    """Move `pitch` by `interval` up (direction=1) or down (direction=-1), keeping the spelling.

    Raises MusicError when the result would need more than a double accidental.
    """
    if direction not in (1, -1):
        raise MusicError("direction must be 1 or -1")
    natural = Pitch.from_diatonic(pitch.diatonic_index + direction * interval.steps)
    alter = pitch.midi + direction * interval.semitones - natural.midi
    return Pitch(natural.letter, alter, natural.octave)


def interval_between(first: Pitch, second: Pitch) -> Interval:
    """The interval between two pitches, measured from the lower one to the higher one."""
    low, high = sorted((first, second), key=lambda p: (p.diatonic_index, p.midi))
    steps = high.diatonic_index - low.diatonic_index
    octaves, simple = divmod(steps, 7)
    offset = high.midi - low.midi - (12 * octaves + _MAJOR_SEMITONES[simple])
    offsets = _PERFECT_OFFSETS if simple in _PERFECT_STEPS else _MAJOR_OFFSETS
    for quality, value in offsets.items():
        if value == offset:
            return Interval(quality, steps + 1)
    raise MusicError(f"no interval name for {first} and {second}")
