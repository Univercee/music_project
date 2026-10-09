"""Builders turning musical data into an AudioSpec the client can play as is."""

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction

from app.exercises.schema import AudioEvent, AudioSpec
from app.music.notation import Score
from app.music.pitch import Pitch
from app.music.rhythm import RhythmLike, beat_length, duration_beats, onset_positions

_CLICK_BEATS = 0.25


def sequence_audio(
    steps: Sequence[Sequence[Pitch]], *, tempo: int, step_beats: float = 1.0
) -> AudioSpec:
    """Play groups of notes one after another; the last group rings twice as long."""
    events: list[AudioEvent] = []
    for index, pitches in enumerate(steps):
        last = index == len(steps) - 1
        events.append(
            AudioEvent(
                notes=[str(p) for p in pitches],
                at=index * step_beats,
                dur=step_beats * (2 if last else 1),
            )
        )
    return AudioSpec(tempo=tempo, events=events)


def score_audio(score: Score, *, tempo: int) -> AudioSpec:
    """Play a notated fragment as written."""
    percussion = score.clef == "percussion"
    events: list[AudioEvent] = []
    position = Fraction(0)
    for note in score.notes():
        beats = duration_beats(note.dur, note.dots)
        if not note.rest:
            events.append(
                AudioEvent(
                    notes=[] if percussion else note.keys,
                    at=float(position),
                    dur=_CLICK_BEATS if percussion else float(beats),
                )
            )
        position += beats
    return AudioSpec(tempo=tempo, timbre="click" if percussion else "piano", events=events)


def rhythm_audio(
    pattern: Sequence[RhythmLike], *, tempo: int, time: str, count_in_beats: int
) -> AudioSpec:
    """Clap a rhythm after a metronome count-in."""
    events = [
        AudioEvent(at=float(position), dur=_CLICK_BEATS) for position in onset_positions(pattern)
    ]
    return AudioSpec(
        tempo=tempo,
        timbre="click",
        events=events,
        count_in_beats=count_in_beats,
        beat=float(beat_length(time)),
    )
