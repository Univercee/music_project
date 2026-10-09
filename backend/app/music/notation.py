"""The Score model: a minimal, renderer-independent description of a notated fragment.

This is the shape stored in content JSON. It is deliberately not tied to any
engraving library; the frontend maps it to its renderer through an adapter.
"""

from __future__ import annotations

from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from app.music.harmony import KEY_PATTERN
from app.music.interval import INTERVAL_PATTERN, Interval
from app.music.pitch import PITCH_CLASS_PATTERN, PITCH_PATTERN
from app.music.rhythm import CELL_PATTERN, TIME_PATTERN, measure_beats, total_beats


def _check_interval(value: str) -> str:
    Interval.parse(value)  # the pattern alone accepts impossible names such as "M5"
    return value


PitchStr = Annotated[str, StringConstraints(pattern=PITCH_PATTERN)]
PitchClassStr = Annotated[str, StringConstraints(pattern=PITCH_CLASS_PATTERN)]
IntervalStr = Annotated[
    str, StringConstraints(pattern=INTERVAL_PATTERN), AfterValidator(_check_interval)
]
KeyStr = Annotated[str, StringConstraints(pattern=KEY_PATTERN)]
TimeStr = Annotated[str, StringConstraints(pattern=TIME_PATTERN)]
CellStr = Annotated[str, StringConstraints(pattern=CELL_PATTERN)]
DurationStr = Literal["w", "h", "q", "8", "16"]
ClefStr = Literal["treble", "bass"]
# Kept in step with harmony.CHORD_QUALITIES / harmony.SCALES by a unit test;
# spelled out as literals so that they become enums in the JSON Schema.
ChordQuality = Literal["maj", "min", "dim", "aug", "dom7", "maj7", "min7", "hdim7", "dim7"]
ScaleKind = Literal[
    "major",
    "natural-minor",
    "harmonic-minor",
    "melodic-minor",
    "dorian",
    "phrygian",
    "lydian",
    "mixolydian",
]


class RhythmValue(BaseModel):
    """A duration without pitch: one tap, click or rest."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    dur: DurationStr
    dots: int = Field(default=0, ge=0, le=2)
    rest: bool = False


class ScoreNote(BaseModel):
    """A note, a chord (several keys) or a rest."""

    model_config = ConfigDict(extra="forbid")

    keys: list[PitchStr] = Field(default_factory=list, max_length=8)
    dur: DurationStr
    dots: int = Field(default=0, ge=0, le=2)
    rest: bool = False

    @model_validator(mode="after")
    def _keys_or_rest(self) -> Self:
        if self.rest == bool(self.keys):
            raise ValueError("a note needs keys, a rest must not have any")
        return self


class Score(BaseModel):
    """One staff of music. `time=None` renders free notes without a time signature."""

    model_config = ConfigDict(extra="forbid")

    clef: Literal["treble", "bass", "percussion"] = "treble"
    key: KeyStr = "C"
    time: TimeStr | None = None
    measures: list[list[ScoreNote]] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def _measures_are_full(self) -> Self:
        if self.time is None:
            return self
        expected = measure_beats(self.time)
        for number, measure in enumerate(self.measures, start=1):
            if total_beats(measure) != expected:
                raise ValueError(f"measure {number} does not add up to {self.time}")
        return self

    def notes(self) -> list[ScoreNote]:
        return [note for measure in self.measures for note in measure]
