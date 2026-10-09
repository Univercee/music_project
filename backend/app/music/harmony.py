"""Chords, scales and keys, all built by stacking intervals on a root."""

from __future__ import annotations

import re

from app.music.interval import Interval, transpose
from app.music.pitch import MusicError, Pitch, PitchClass

CHORD_QUALITIES: dict[str, tuple[str, ...]] = {
    "maj": ("P1", "M3", "P5"),
    "min": ("P1", "m3", "P5"),
    "dim": ("P1", "m3", "d5"),
    "aug": ("P1", "M3", "A5"),
    "dom7": ("P1", "M3", "P5", "m7"),
    "maj7": ("P1", "M3", "P5", "M7"),
    "min7": ("P1", "m3", "P5", "m7"),
    "hdim7": ("P1", "m3", "d5", "m7"),
    "dim7": ("P1", "m3", "d5", "d7"),
}

SCALES: dict[str, tuple[str, ...]] = {
    "major": ("P1", "M2", "M3", "P4", "P5", "M6", "M7"),
    "natural-minor": ("P1", "M2", "m3", "P4", "P5", "m6", "m7"),
    "harmonic-minor": ("P1", "M2", "m3", "P4", "P5", "m6", "M7"),
    "melodic-minor": ("P1", "M2", "m3", "P4", "P5", "M6", "M7"),
    "dorian": ("P1", "M2", "m3", "P4", "P5", "M6", "m7"),
    "phrygian": ("P1", "m2", "m3", "P4", "P5", "m6", "m7"),
    "lydian": ("P1", "M2", "M3", "A4", "P5", "M6", "M7"),
    "mixolydian": ("P1", "M2", "M3", "P4", "P5", "M6", "m7"),
}

# "C", "F#", "Bb" are major keys; a trailing "m" marks the (natural) minor: "Am", "F#m".
KEY_PATTERN = r"^[A-G](#|b)?m?$"
_KEY_RE = re.compile(KEY_PATTERN)


def build_chord(root: Pitch, quality: str, inversion: int = 0) -> list[Pitch]:
    """Chord tones from the bottom up. Each inversion moves the lowest tone up an octave."""
    if quality not in CHORD_QUALITIES:
        raise MusicError(f"unknown chord quality: {quality!r}")
    tones = [transpose(root, Interval.parse(name)) for name in CHORD_QUALITIES[quality]]
    if not 0 <= inversion < len(tones):
        raise MusicError(f"chord {quality!r} has no inversion {inversion}")
    for _ in range(inversion):
        lowest = tones.pop(0)
        tones.append(Pitch(lowest.letter, lowest.alter, lowest.octave + 1))
    return tones


def build_scale(tonic: Pitch, kind: str, *, with_octave: bool = True) -> list[Pitch]:
    """One ascending octave of the scale, by default closed with the upper tonic."""
    if kind not in SCALES:
        raise MusicError(f"unknown scale: {kind!r}")
    names = SCALES[kind] + (("P8",) if with_octave else ())
    return [transpose(tonic, Interval.parse(name)) for name in names]


def key_alterations(key: str) -> dict[str, int]:
    """Alteration applied to each letter by the key signature, e.g. "G" -> {"F": 1, ...}."""
    if not _KEY_RE.match(key):
        raise MusicError(f"invalid key: {key!r}")
    minor = key.endswith("m")
    tonic = PitchClass.parse(key.removesuffix("m"))
    scale = build_scale(
        Pitch(tonic.letter, tonic.alter, 4),
        "natural-minor" if minor else "major",
        with_octave=False,
    )
    return {pitch.letter: pitch.alter for pitch in scale}


def diatonic_range(key: str, low: Pitch, high: Pitch) -> list[Pitch]:
    """Pitches of the key's scale lying on staff positions from `low` to `high` inclusive."""
    alterations = key_alterations(key)
    return [
        Pitch(natural.letter, alterations[natural.letter], natural.octave)
        for natural in (
            Pitch.from_diatonic(i) for i in range(low.diatonic_index, high.diatonic_index + 1)
        )
    ]
