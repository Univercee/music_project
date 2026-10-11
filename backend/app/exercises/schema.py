"""The wire contract between the exercise engine and the client."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AfterValidator, Field, StringConstraints

from app.core.schema import CamelModel
from app.music.notation import (
    ClefStr,
    KeyStr,
    PitchStr,
    RhythmValue,
    Score,
    TimeStr,
    Widget,
)
from app.music.tokens import TOKEN_PATTERN, validate_token

MusicToken = Annotated[
    str,
    StringConstraints(pattern=TOKEN_PATTERN),
    AfterValidator(validate_token),
    Widget("music-token"),
]

# --------------------------------------------------------------------------- answers


class ChoiceAnswer(CamelModel):
    kind: Literal["choice"] = "choice"
    selected: list[str] = Field(max_length=16)


class NotesAnswer(CamelModel):
    kind: Literal["notes"] = "notes"
    notes: list[PitchStr] = Field(max_length=64)


class OnsetsAnswer(CamelModel):
    """Tap times in milliseconds from the start of the pattern, on the audio clock."""

    kind: Literal["onsets"] = "onsets"
    onsets_ms: list[float] = Field(max_length=256)


class RhythmAnswer(CamelModel):
    kind: Literal["rhythm"] = "rhythm"
    pattern: list[RhythmValue] = Field(max_length=64)


AnswerModel = ChoiceAnswer | NotesAnswer | OnsetsAnswer | RhythmAnswer
Answer = Annotated[AnswerModel, Field(discriminator="kind")]

# ----------------------------------------------------------------------------- audio


class AudioEvent(CamelModel):
    """Notes sounding together. No notes means an unpitched click."""

    notes: list[PitchStr] = Field(default_factory=list)
    at: float = Field(ge=0, description="Start, in quarter notes from the beginning")
    dur: float = Field(gt=0, description="Length in quarter notes")


class AudioSpec(CamelModel):
    """Everything the client needs to play a fragment; it never decides what to play."""

    tempo: int = Field(ge=30, le=240, description="Quarter notes per minute")
    timbre: Literal["piano", "click"] = "piano"
    events: list[AudioEvent]
    count_in_beats: int = Field(default=0, ge=0, le=8)
    beat: float = Field(default=1.0, gt=0, description="Metronome beat in quarter notes")


# --------------------------------------------------------------------------- stimuli


class NotationStimulus(CamelModel):
    kind: Literal["notation"] = "notation"
    score: Score


class AudioStimulus(CamelModel):
    kind: Literal["audio"] = "audio"
    audio: AudioSpec
    max_plays: int | None = Field(default=None, ge=1)


Stimulus = Annotated[NotationStimulus | AudioStimulus, Field(discriminator="kind")]

# ------------------------------------------------------------------------- responses


class ChoiceOption(CamelModel):
    """An option shows either localized text or a music token rendered by the client."""

    id: str
    text: str | None = None
    music: MusicToken | None = None


class ChoiceResponse(CamelModel):
    kind: Literal["choice"] = "choice"
    options: list[ChoiceOption]
    multiple: bool = False


class StaffResponse(CamelModel):
    """Notes are entered on a staff.

    single   - one note; `fixed` notes are shown before it (e.g. the root of an interval)
    chord    - several notes in one column; `fixed` notes are part of the chord and locked
    sequence - one note per sounding value of `measures`; `fixed` pre-fills the first ones
    """

    kind: Literal["staff"] = "staff"
    mode: Literal["single", "chord", "sequence"]
    clef: ClefStr = "treble"
    key: KeyStr = "C"
    key_alterations: dict[str, int] = Field(
        default_factory=dict, description="Alteration the key signature gives each letter"
    )
    time: TimeStr | None = None
    fixed: list[PitchStr] = Field(default_factory=list)
    measures: list[list[RhythmValue]] | None = None
    accidentals: bool = False


class KeyboardResponse(CamelModel):
    kind: Literal["keyboard"] = "keyboard"
    low: PitchStr
    high: PitchStr
    max_notes: int = Field(default=1, ge=1, le=8)
    fixed: list[PitchStr] = Field(default_factory=list)


class TapResponse(CamelModel):
    kind: Literal["tap"] = "tap"
    tempo: int
    time: TimeStr
    count_in_beats: int
    beat: float = Field(description="Metronome beat in quarter notes")
    total_beats: float = Field(description="Pattern length in quarter notes")


class RhythmBuilderResponse(CamelModel):
    kind: Literal["rhythm-builder"] = "rhythm-builder"
    palette: list[RhythmValue]
    time: TimeStr
    total_beats: float = Field(description="Pattern length in quarter notes")


Response = Annotated[
    ChoiceResponse | StaffResponse | KeyboardResponse | TapResponse | RhythmBuilderResponse,
    Field(discriminator="kind"),
]

# -------------------------------------------------------------------------- exercise


class Prompt(CamelModel):
    """`text` is custom localized wording; without it the client uses its default for the type.

    `params` are music tokens for the default wording, e.g. {"note": "note:A4"}.
    """

    text: str | None = None
    params: dict[str, str] = Field(default_factory=dict)


class PublicExercise(CamelModel):
    """An exercise as sent to the client: it never contains the solution."""

    type: str
    prompt: Prompt
    stimuli: list[Stimulus] = Field(default_factory=list)
    response: Response
