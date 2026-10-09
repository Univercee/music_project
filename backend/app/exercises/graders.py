"""The five graders. Pure functions returning a score in [0, 1]."""

from __future__ import annotations

from collections.abc import Hashable, Iterable, Sequence
from fractions import Fraction
from typing import Literal

from app.music.pitch import Pitch
from app.music.rhythm import RhythmLike, onset_positions, total_beats

# strict: C# and Db are different answers; equivalent: only the sound matters.
EnharmonicPolicy = Literal["strict", "equivalent"]
# strict: the octave must match; ignore: any octave is accepted.
OctavePolicy = Literal["strict", "ignore"]


def _pitch_key(pitch: Pitch, enharmonic: EnharmonicPolicy, octave: OctavePolicy) -> Hashable:
    if enharmonic == "equivalent":
        return pitch.midi if octave == "strict" else pitch.midi % 12
    if octave == "strict":
        return (pitch.letter, pitch.alter, pitch.octave)
    return (pitch.letter, pitch.alter)


def grade_choice(correct: Iterable[str], selected: Iterable[str]) -> float:
    return 1.0 if set(correct) == set(selected) else 0.0


def grade_pitch_set(
    expected: Iterable[Pitch],
    given: Iterable[Pitch],
    *,
    enharmonic: EnharmonicPolicy = "strict",
    octave: OctavePolicy = "strict",
) -> float:
    """Order-insensitive comparison; partial credit is shared notes over all notes."""
    want = {_pitch_key(p, enharmonic, octave) for p in expected}
    got = {_pitch_key(p, enharmonic, octave) for p in given}
    union = want | got
    return len(want & got) / len(union) if union else 1.0


def grade_note_sequence(
    expected: Sequence[Pitch],
    given: Sequence[Pitch],
    *,
    enharmonic: EnharmonicPolicy = "strict",
    octave: OctavePolicy = "strict",
    skip: int = 0,
) -> tuple[float, list[bool]]:
    """Position-by-position comparison. The first `skip` notes were given and are not scored.

    Returns the score and a correctness mark for every expected position.
    """
    marks = [
        index < len(given)
        and _pitch_key(given[index], enharmonic, octave) == _pitch_key(want, enharmonic, octave)
        for index, want in enumerate(expected)
    ]
    scored = marks[skip:]
    extra = max(0, len(given) - len(expected))
    total = len(scored) + extra
    return (sum(scored) / total if total else 1.0), marks


def match_onsets(
    expected_ms: Sequence[float], taps_ms: Sequence[float], tolerance_ms: float
) -> list[float | None]:
    """Pair each expected onset with the closest unused tap within tolerance.

    Returns the signed deviation (tap - expected) per expected onset, or None for a miss.
    """
    taps = sorted(taps_ms)
    used = [False] * len(taps)
    deviations: list[float | None] = []
    for onset in expected_ms:
        best: int | None = None
        for index, tap in enumerate(taps):
            if used[index] or abs(tap - onset) > tolerance_ms:
                continue
            if best is None or abs(tap - onset) < abs(taps[best] - onset):
                best = index
        if best is None:
            deviations.append(None)
        else:
            used[best] = True
            deviations.append(round(taps[best] - onset, 1))
    return deviations


def grade_onsets(
    expected_ms: Sequence[float], taps_ms: Sequence[float], tolerance_ms: float
) -> tuple[float, list[float | None]]:
    """Hits over the larger of expected and actual tap counts: misses and extras both cost."""
    deviations = match_onsets(expected_ms, taps_ms, tolerance_ms)
    hits = sum(d is not None for d in deviations)
    total = max(len(expected_ms), len(taps_ms))
    return (hits / total if total else 1.0), deviations


def _rhythm_marks(pattern: Sequence[RhythmLike]) -> set[tuple[str, Fraction]]:
    marks = {("onset", position) for position in onset_positions(pattern)}
    marks.add(("end", total_beats(pattern)))
    return marks


def grade_rhythm_sequence(expected: Sequence[RhythmLike], given: Sequence[RhythmLike]) -> float:
    """Compare what is heard: the onset positions and the total length.

    Two notations that sound the same when clapped (a quarter versus an eighth
    plus an eighth rest) are equally correct.
    """
    want, got = _rhythm_marks(expected), _rhythm_marks(given)
    return len(want & got) / len(want | got)
