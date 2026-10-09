"""interval-build and chord-build: construct an interval or a chord on a given note."""

from __future__ import annotations

from collections.abc import Sequence
from random import Random
from typing import Literal, Self

from pydantic import Field, model_validator

from app.core.schema import CamelModel, L10nKey
from app.exercises.base import ExerciseType, Grade, Translate, expect
from app.exercises.generation import GeneratorBase
from app.exercises.graders import EnharmonicPolicy, grade_pitch_set
from app.exercises.schema import (
    AnswerModel,
    KeyboardResponse,
    NotesAnswer,
    Prompt,
    PublicExercise,
    Response,
    StaffResponse,
)
from app.music.harmony import build_chord
from app.music.interval import Interval, transpose
from app.music.notation import ChordQuality, ClefStr, IntervalStr, PitchStr
from app.music.pitch import MusicError, Pitch, natural_range

InputKind = Literal["staff", "keyboard"]
_MAX_TRIES = 50


class BuildGrading(CamelModel):
    """Spelling matters on the staff (A up a major third is C#, not Db) but not on keys."""

    enharmonic: EnharmonicPolicy | None = None

    def policy(self, input_kind: InputKind) -> EnharmonicPolicy:
        return self.enharmonic or ("strict" if input_kind == "staff" else "equivalent")


def _keyboard_span(pitches: Sequence[Pitch]) -> tuple[str, str]:
    """Whole octaves, C to B, covering all the pitches."""
    sounding = [Pitch.from_midi(p.midi) for p in pitches]
    low = min(p.octave for p in sounding)
    high = max(p.octave for p in sounding)
    return f"C{low}", f"B{high}"


def _plainly_spelled(pitches: Sequence[Pitch]) -> bool:
    return all(abs(p.alter) <= 1 for p in pitches)


class RootRangeParams(CamelModel):
    clef: ClefStr = "treble"
    root_range: tuple[PitchStr, PitchStr] = ("C4", "C5")
    input: InputKind = "staff"

    def roots(self) -> list[Pitch]:
        low, high = (Pitch.parse(p) for p in self.root_range)
        return natural_range(low, high)


# ------------------------------------------------------------------ interval-build


class IntervalBuildData(CamelModel):
    clef: ClefStr = "treble"
    root: PitchStr
    interval: IntervalStr
    direction: Literal["up", "down"] = "up"
    input: InputKind = "staff"

    def target(self) -> Pitch:
        step = 1 if self.direction == "up" else -1
        return transpose(Pitch.parse(self.root), Interval.parse(self.interval), step)

    @model_validator(mode="after")
    def _target_is_spellable(self) -> Self:
        self.target()
        return self


class IntervalBuildSpec(CamelModel):
    type: Literal["interval-build"] = "interval-build"
    prompt: L10nKey | None = None
    data: IntervalBuildData
    grading: BuildGrading = Field(default_factory=BuildGrading)


class IntervalBuildParams(RootRangeParams):
    intervals: list[IntervalStr] = Field(min_length=1)
    direction: Literal["up", "down"] = "up"


class IntervalBuildGenerator(GeneratorBase):
    type: Literal["interval-build"] = "interval-build"
    params: IntervalBuildParams


class IntervalBuild(ExerciseType[IntervalBuildSpec, IntervalBuildParams]):
    name = "interval-build"
    spec_model = IntervalBuildSpec
    generator_model = IntervalBuildGenerator

    def public(self, spec: IntervalBuildSpec, t: Translate) -> PublicExercise:
        data = spec.data
        response: Response
        if data.input == "staff":
            response = StaffResponse(
                mode="single", clef=data.clef, fixed=[data.root], accidentals=True
            )
        else:
            low, high = _keyboard_span([Pitch.parse(data.root), data.target()])
            response = KeyboardResponse(low=low, high=high, fixed=[data.root])
        params = {
            "interval": f"interval:{data.interval}",
            "root": f"note:{data.root}",
            "direction": data.direction,
        }
        return PublicExercise(
            type=self.name, prompt=Prompt(text=t(spec.prompt), params=params), response=response
        )

    def solution(self, spec: IntervalBuildSpec) -> AnswerModel:
        return NotesAnswer(notes=[str(spec.data.target())])

    def grade(self, spec: IntervalBuildSpec, answer: AnswerModel) -> Grade:
        given = [Pitch.parse(note) for note in expect(answer, NotesAnswer).notes]
        policy = spec.grading.policy(spec.data.input)
        matches = grade_pitch_set([spec.data.target()], given, enharmonic=policy)
        score = 1.0 if len(given) == 1 and matches == 1.0 else 0.0
        return Grade(score=score, correct=score == 1.0)

    def generate(self, params: IntervalBuildParams, rng: Random) -> IntervalBuildSpec:
        roots = params.roots()
        for _ in range(_MAX_TRIES):
            try:
                data = IntervalBuildData(
                    clef=params.clef,
                    root=str(rng.choice(roots)),
                    interval=rng.choice(params.intervals),
                    direction=params.direction,
                    input=params.input,
                )
            except ValueError:
                continue
            if _plainly_spelled([data.target()]):
                return IntervalBuildSpec(data=data)
        raise MusicError("no interval in the pool can be built without double accidentals")


# --------------------------------------------------------------------- chord-build


class ChordBuildData(CamelModel):
    clef: ClefStr = "treble"
    root: PitchStr
    quality: ChordQuality
    input: InputKind = "staff"

    def tones(self) -> list[Pitch]:
        return build_chord(Pitch.parse(self.root), self.quality)

    @model_validator(mode="after")
    def _tones_are_spellable(self) -> Self:
        self.tones()
        return self


class ChordBuildSpec(CamelModel):
    type: Literal["chord-build"] = "chord-build"
    prompt: L10nKey | None = None
    data: ChordBuildData
    grading: BuildGrading = Field(default_factory=BuildGrading)


class ChordBuildParams(RootRangeParams):
    qualities: list[ChordQuality] = Field(min_length=1)


class ChordBuildGenerator(GeneratorBase):
    type: Literal["chord-build"] = "chord-build"
    params: ChordBuildParams


class ChordBuild(ExerciseType[ChordBuildSpec, ChordBuildParams]):
    """The root is given and locked; the learner adds the remaining chord tones."""

    name = "chord-build"
    spec_model = ChordBuildSpec
    generator_model = ChordBuildGenerator

    def public(self, spec: ChordBuildSpec, t: Translate) -> PublicExercise:
        data = spec.data
        tones = data.tones()
        response: Response
        if data.input == "staff":
            response = StaffResponse(
                mode="chord", clef=data.clef, fixed=[data.root], accidentals=True
            )
        else:
            low, high = _keyboard_span(tones)
            response = KeyboardResponse(low=low, high=high, max_notes=len(tones), fixed=[data.root])
        params = {"chord": f"chord:{data.quality}", "root": f"note:{data.root}"}
        return PublicExercise(
            type=self.name, prompt=Prompt(text=t(spec.prompt), params=params), response=response
        )

    def solution(self, spec: ChordBuildSpec) -> AnswerModel:
        return NotesAnswer(notes=[str(tone) for tone in spec.data.tones()])

    def grade(self, spec: ChordBuildSpec, answer: AnswerModel) -> Grade:
        given = [Pitch.parse(note) for note in expect(answer, NotesAnswer).notes]
        given.append(Pitch.parse(spec.data.root))  # the root is given, a client may omit it
        policy = spec.grading.policy(spec.data.input)
        score = grade_pitch_set(spec.data.tones(), given, enharmonic=policy)
        return Grade(score=score, correct=score == 1.0)

    def generate(self, params: ChordBuildParams, rng: Random) -> ChordBuildSpec:
        roots = params.roots()
        for _ in range(_MAX_TRIES):
            try:
                data = ChordBuildData(
                    clef=params.clef,
                    root=str(rng.choice(roots)),
                    quality=rng.choice(params.qualities),
                    input=params.input,
                )
            except ValueError:
                continue
            if _plainly_spelled(data.tones()):
                return ChordBuildSpec(data=data)
        raise MusicError("no chord in the pool can be built without double accidentals")
