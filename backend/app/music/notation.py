"""The Score model: a minimal, renderer-independent description of a notated fragment.

This is the shape stored in content JSON. It is deliberately not tied to any
engraving library; the frontend maps it to its renderer through an adapter.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Any, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    GetJsonSchemaHandler,
    StringConstraints,
    model_validator,
)
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import CoreSchema

from app.music.harmony import KEY_PATTERN
from app.music.interval import INTERVAL_PATTERN, Interval
from app.music.pitch import PITCH_CLASS_PATTERN, PITCH_PATTERN
from app.music.rhythm import CELL_PATTERN, TIME_PATTERN, measure_beats, total_beats


def _check_interval(value: str) -> str:
    Interval.parse(value)  # the pattern alone accepts impossible names such as "M5"
    return value


@dataclass(frozen=True, slots=True)
class Widget:
    """Marks a type with the kind of editor its values take: `x-widget` in JSON Schema.

    The pattern of a pitch says what is valid, not what it is. An editor that
    reads the schema needs the second: "a note" gets a note picker, "a score" a
    staff to write on. A widget name the editor does not know falls back to a
    plain field, so naming a new kind here never breaks an older client.
    """

    name: str

    def __get_pydantic_json_schema__(
        self, core_schema: CoreSchema, handler: GetJsonSchemaHandler
    ) -> JsonSchemaValue:
        schema = handler(core_schema)
        schema["x-widget"] = self.name
        return schema


def widget(name: str) -> dict[str, Any]:
    """The same mark for a model: `model_config = ConfigDict(json_schema_extra=widget(...))`."""
    return {"x-widget": name}


PitchStr = Annotated[str, StringConstraints(pattern=PITCH_PATTERN), Widget("note")]
PitchClassStr = Annotated[str, StringConstraints(pattern=PITCH_CLASS_PATTERN)]
IntervalStr = Annotated[
    str,
    StringConstraints(pattern=INTERVAL_PATTERN),
    AfterValidator(_check_interval),
    Widget("interval"),
]
KeyStr = Annotated[str, StringConstraints(pattern=KEY_PATTERN), Widget("key")]
TimeStr = Annotated[str, StringConstraints(pattern=TIME_PATTERN), Widget("time")]
CellStr = Annotated[str, StringConstraints(pattern=CELL_PATTERN), Widget("rhythm-cell")]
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

    model_config = ConfigDict(extra="forbid", frozen=True, json_schema_extra=widget("rhythm-value"))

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

    model_config = ConfigDict(extra="forbid", json_schema_extra=widget("score"))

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
