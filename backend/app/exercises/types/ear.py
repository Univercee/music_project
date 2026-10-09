"""Ear training: recognise an interval, a chord or a scale by its sound."""

from __future__ import annotations

from collections.abc import Sequence
from random import Random
from typing import Literal, Self

from pydantic import Field, model_validator

from app.core.schema import CamelModel, L10nKey
from app.exercises.audio import sequence_audio
from app.exercises.base import ExerciseType, Grade, Translate, expect
from app.exercises.generation import GeneratorBase
from app.exercises.graders import grade_choice
from app.exercises.schema import (
    AnswerModel,
    AudioSpec,
    AudioStimulus,
    ChoiceAnswer,
    ChoiceOption,
    ChoiceResponse,
    Prompt,
    PublicExercise,
)
from app.music.harmony import build_chord, build_scale
from app.music.interval import Interval, transpose
from app.music.notation import ChordQuality, IntervalStr, PitchStr, ScaleKind
from app.music.pitch import MusicError, Pitch, chromatic_range

_MAX_TRIES = 50
_INTERVAL_TEMPO = 66
_CHORD_TEMPO = 72
_SCALE_TEMPO = 100

IntervalMode = Literal["melodic-asc", "melodic-desc", "harmonic"]
ChordMode = Literal["harmonic", "arpeggio"]


def _check_options(answer: str, options: Sequence[str]) -> None:
    if len(set(options)) != len(options):
        raise ValueError("options must be unique")
    if answer not in options:
        raise ValueError("the correct answer must be among the options")


def _ear_exercise(
    kind: str, type_name: str, prompt: str | None, audio: AudioSpec, options: Sequence[str]
) -> PublicExercise:
    return PublicExercise(
        type=type_name,
        prompt=Prompt(text=prompt),
        stimuli=[AudioStimulus(audio=audio)],
        response=ChoiceResponse(
            options=[ChoiceOption(id=option, music=f"{kind}:{option}") for option in options]
        ),
    )


class RootRange(CamelModel):
    """Roots are drawn from every semitone of the range so that no pitch can be memorised."""

    root_range: tuple[PitchStr, PitchStr] = ("C4", "C5")

    def roots(self) -> list[Pitch]:
        low, high = (Pitch.parse(p) for p in self.root_range)
        return chromatic_range(low, high)


# -------------------------------------------------------------------- interval-ear


class IntervalEarData(CamelModel):
    root: PitchStr
    interval: IntervalStr
    mode: IntervalMode = "melodic-asc"
    options: list[IntervalStr] = Field(min_length=2, max_length=13)

    def pitches(self) -> tuple[Pitch, Pitch]:
        low = Pitch.parse(self.root)
        return low, transpose(low, Interval.parse(self.interval))

    @model_validator(mode="after")
    def _is_consistent(self) -> Self:
        _check_options(self.interval, self.options)
        self.pitches()
        return self


class IntervalEarSpec(CamelModel):
    type: Literal["interval-ear"] = "interval-ear"
    prompt: L10nKey | None = None
    data: IntervalEarData


class IntervalEarParams(RootRange):
    intervals: list[IntervalStr] = Field(min_length=2, max_length=13)
    mode: IntervalMode | list[IntervalMode] = "melodic-asc"


class IntervalEarGenerator(GeneratorBase):
    type: Literal["interval-ear"] = "interval-ear"
    params: IntervalEarParams


class IntervalEar(ExerciseType[IntervalEarSpec, IntervalEarParams]):
    name = "interval-ear"
    spec_model = IntervalEarSpec
    generator_model = IntervalEarGenerator

    def public(self, spec: IntervalEarSpec, t: Translate) -> PublicExercise:
        low, high = spec.data.pitches()
        steps: list[list[Pitch]]
        if spec.data.mode == "harmonic":
            steps = [[low, high]]
        elif spec.data.mode == "melodic-asc":
            steps = [[low], [high]]
        else:
            steps = [[high], [low]]
        audio = sequence_audio(steps, tempo=_INTERVAL_TEMPO)
        return _ear_exercise("interval", self.name, t(spec.prompt), audio, spec.data.options)

    def solution(self, spec: IntervalEarSpec) -> AnswerModel:
        return ChoiceAnswer(selected=[spec.data.interval])

    def grade(self, spec: IntervalEarSpec, answer: AnswerModel) -> Grade:
        score = grade_choice([spec.data.interval], expect(answer, ChoiceAnswer).selected)
        return Grade(score=score, correct=score == 1.0)

    def generate(self, params: IntervalEarParams, rng: Random) -> IntervalEarSpec:
        modes = params.mode if isinstance(params.mode, list) else [params.mode]
        roots = params.roots()
        for _ in range(_MAX_TRIES):
            try:
                data = IntervalEarData(
                    root=str(rng.choice(roots)),
                    interval=rng.choice(params.intervals),
                    mode=rng.choice(modes),
                    options=params.intervals,
                )
            except ValueError:
                continue
            return IntervalEarSpec(data=data)
        raise MusicError("could not generate an interval from the given pool")


# ----------------------------------------------------------------------- chord-ear


class ChordEarData(CamelModel):
    root: PitchStr
    quality: ChordQuality
    mode: ChordMode = "harmonic"
    options: list[ChordQuality] = Field(min_length=2, max_length=9)

    def tones(self) -> list[Pitch]:
        return build_chord(Pitch.parse(self.root), self.quality)

    @model_validator(mode="after")
    def _is_consistent(self) -> Self:
        _check_options(self.quality, self.options)
        self.tones()
        return self


class ChordEarSpec(CamelModel):
    type: Literal["chord-ear"] = "chord-ear"
    prompt: L10nKey | None = None
    data: ChordEarData


class ChordEarParams(RootRange):
    qualities: list[ChordQuality] = Field(min_length=2, max_length=9)
    mode: ChordMode | list[ChordMode] = "harmonic"


class ChordEarGenerator(GeneratorBase):
    type: Literal["chord-ear"] = "chord-ear"
    params: ChordEarParams


class ChordEar(ExerciseType[ChordEarSpec, ChordEarParams]):
    name = "chord-ear"
    spec_model = ChordEarSpec
    generator_model = ChordEarGenerator

    def public(self, spec: ChordEarSpec, t: Translate) -> PublicExercise:
        tones = spec.data.tones()
        steps = [tones] if spec.data.mode == "harmonic" else [*([tone] for tone in tones), tones]
        audio = sequence_audio(steps, tempo=_CHORD_TEMPO)
        return _ear_exercise("chord", self.name, t(spec.prompt), audio, spec.data.options)

    def solution(self, spec: ChordEarSpec) -> AnswerModel:
        return ChoiceAnswer(selected=[spec.data.quality])

    def grade(self, spec: ChordEarSpec, answer: AnswerModel) -> Grade:
        score = grade_choice([spec.data.quality], expect(answer, ChoiceAnswer).selected)
        return Grade(score=score, correct=score == 1.0)

    def generate(self, params: ChordEarParams, rng: Random) -> ChordEarSpec:
        modes = params.mode if isinstance(params.mode, list) else [params.mode]
        roots = params.roots()
        for _ in range(_MAX_TRIES):
            try:
                data = ChordEarData(
                    root=str(rng.choice(roots)),
                    quality=rng.choice(params.qualities),
                    mode=rng.choice(modes),
                    options=params.qualities,
                )
            except ValueError:
                continue
            return ChordEarSpec(data=data)
        raise MusicError("could not generate a chord from the given pool")


# ----------------------------------------------------------------------- scale-ear


class ScaleEarData(CamelModel):
    tonic: PitchStr
    scale: ScaleKind
    options: list[ScaleKind] = Field(min_length=2, max_length=8)

    def pitches(self) -> list[Pitch]:
        return build_scale(Pitch.parse(self.tonic), self.scale)

    @model_validator(mode="after")
    def _is_consistent(self) -> Self:
        _check_options(self.scale, self.options)
        self.pitches()
        return self


class ScaleEarSpec(CamelModel):
    type: Literal["scale-ear"] = "scale-ear"
    prompt: L10nKey | None = None
    data: ScaleEarData


class ScaleEarParams(RootRange):
    scales: list[ScaleKind] = Field(min_length=2, max_length=8)


class ScaleEarGenerator(GeneratorBase):
    type: Literal["scale-ear"] = "scale-ear"
    params: ScaleEarParams


class ScaleEar(ExerciseType[ScaleEarSpec, ScaleEarParams]):
    name = "scale-ear"
    spec_model = ScaleEarSpec
    generator_model = ScaleEarGenerator

    def public(self, spec: ScaleEarSpec, t: Translate) -> PublicExercise:
        steps = [[pitch] for pitch in spec.data.pitches()]
        audio = sequence_audio(steps, tempo=_SCALE_TEMPO, step_beats=0.5)
        return _ear_exercise("scale", self.name, t(spec.prompt), audio, spec.data.options)

    def solution(self, spec: ScaleEarSpec) -> AnswerModel:
        return ChoiceAnswer(selected=[spec.data.scale])

    def grade(self, spec: ScaleEarSpec, answer: AnswerModel) -> Grade:
        score = grade_choice([spec.data.scale], expect(answer, ChoiceAnswer).selected)
        return Grade(score=score, correct=score == 1.0)

    def generate(self, params: ScaleEarParams, rng: Random) -> ScaleEarSpec:
        roots = params.roots()
        for _ in range(_MAX_TRIES):
            try:
                data = ScaleEarData(
                    tonic=str(rng.choice(roots)),
                    scale=rng.choice(params.scales),
                    options=params.scales,
                )
            except ValueError:
                continue
            return ScaleEarSpec(data=data)
        raise MusicError("could not generate a scale from the given pool")
