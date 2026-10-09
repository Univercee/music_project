"""Pitches and pitch classes in scientific pitch notation."""

from __future__ import annotations

import re
from dataclasses import dataclass

LETTERS = "CDEFGAB"
_SEMITONES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

PITCH_PATTERN = r"^[A-G](##?|bb?)?[0-9]$"
PITCH_CLASS_PATTERN = r"^[A-G](##?|bb?)?$"
_PITCH_RE = re.compile(r"^([A-G])(##?|bb?)?([0-9])$")
_PITCH_CLASS_RE = re.compile(r"^([A-G])(##?|bb?)?$")

# One conventional spelling per chromatic step, used when only the sound matters.
_CHROMATIC_SPELLING = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")


class MusicError(ValueError):
    """Raised for malformed or musically impossible values."""


def _parse_alter(text: str | None) -> int:
    if not text:
        return 0
    return len(text) if text[0] == "#" else -len(text)


def _format_alter(alter: int) -> str:
    return "#" * alter if alter >= 0 else "b" * -alter


@dataclass(frozen=True, slots=True)
class PitchClass:
    """A note name without an octave: C, F#, Bb."""

    letter: str
    alter: int = 0

    def __post_init__(self) -> None:
        if self.letter not in LETTERS or not -2 <= self.alter <= 2:
            raise MusicError(f"invalid pitch class: {self.letter!r} alter={self.alter}")

    @classmethod
    def parse(cls, text: str) -> PitchClass:
        match = _PITCH_CLASS_RE.match(text)
        if not match:
            raise MusicError(f"invalid pitch class: {text!r}")
        return cls(match[1], _parse_alter(match[2]))

    @property
    def chroma(self) -> int:
        """Position within the octave, 0..11, ignoring spelling."""
        return (_SEMITONES[self.letter] + self.alter) % 12

    def __str__(self) -> str:
        return f"{self.letter}{_format_alter(self.alter)}"


@dataclass(frozen=True, slots=True)
class Pitch:
    """A spelled pitch: letter, alteration (-2..2) and octave (0..9)."""

    letter: str
    alter: int
    octave: int

    def __post_init__(self) -> None:
        if self.letter not in LETTERS or not -2 <= self.alter <= 2 or not 0 <= self.octave <= 9:
            raise MusicError(
                f"invalid pitch: {self.letter!r} alter={self.alter} octave={self.octave}"
            )

    @classmethod
    def parse(cls, text: str) -> Pitch:
        match = _PITCH_RE.match(text)
        if not match:
            raise MusicError(f"invalid pitch: {text!r}")
        return cls(match[1], _parse_alter(match[2]), int(match[3]))

    @classmethod
    def from_diatonic(cls, index: int, alter: int = 0) -> Pitch:
        """Build a pitch from its diatonic index (see `diatonic_index`)."""
        octave, step = divmod(index, 7)
        return cls(LETTERS[step], alter, octave)

    @classmethod
    def from_midi(cls, midi: int) -> Pitch:
        """Spell a MIDI number conventionally (C#, Eb, F#, Ab, Bb)."""
        octave, chroma = divmod(midi, 12)
        pitch_class = PitchClass.parse(_CHROMATIC_SPELLING[chroma])
        return cls(pitch_class.letter, pitch_class.alter, octave - 1)

    @property
    def midi(self) -> int:
        return 12 * (self.octave + 1) + _SEMITONES[self.letter] + self.alter

    @property
    def diatonic_index(self) -> int:
        """Count of staff steps above C0; ignores alteration. C4 -> 28, D4 -> 29."""
        return self.octave * 7 + LETTERS.index(self.letter)

    @property
    def pitch_class(self) -> PitchClass:
        return PitchClass(self.letter, self.alter)

    def __str__(self) -> str:
        return f"{self.letter}{_format_alter(self.alter)}{self.octave}"


def natural_range(low: Pitch, high: Pitch) -> list[Pitch]:
    """All natural (white-key) pitches from `low` to `high` inclusive, ascending."""
    if low.diatonic_index > high.diatonic_index:
        raise MusicError(f"empty range: {low}..{high}")
    return [Pitch.from_diatonic(i) for i in range(low.diatonic_index, high.diatonic_index + 1)]


def chromatic_range(low: Pitch, high: Pitch) -> list[Pitch]:
    """Every semitone from `low` to `high` inclusive, conventionally spelled."""
    if low.midi > high.midi:
        raise MusicError(f"empty range: {low}..{high}")
    return [Pitch.from_midi(m) for m in range(low.midi, high.midi + 1)]
