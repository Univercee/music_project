"""rhythm-tap (perform a notated rhythm) and rhythm-dictation (notate a heard rhythm)."""

from __future__ import annotations

from random import Random
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from app.core.schema import CamelModel, L10nKey
from app.exercises.audio import rhythm_audio
from app.exercises.base import ExerciseType, Grade, Translate, expect
from app.exercises.generation import GeneratorBase, palette_from_cells, random_rhythm
from app.exercises.graders import grade_onsets, grade_rhythm_sequence
from app.exercises.schema import (
    AnswerModel,
    AudioStimulus,
    NotationStimulus,
    OnsetsAnswer,
    Prompt,
    PublicExercise,
    RhythmAnswer,
    RhythmBuilderResponse,
    TapResponse,
)
from app.music.notation import CellStr, RhythmValue, Score, ScoreNote, TimeStr, Widget
from app.music.rhythm import (
    beat_length,
    beats_to_ms,
    onset_positions,
    split_measures,
    total_beats,
)


class RhythmData(CamelModel):
    time: TimeStr = "4/4"
    tempo: int = Field(default=80, ge=40, le=160)
    pattern: list[RhythmValue] = Field(min_length=1, max_length=64)
    count_in_beats: int = Field(default=4, ge=1, le=8)

    @model_validator(mode="after")
    def _fills_whole_measures(self) -> Self:
        split_measures(self.pattern, self.time)
        if all(value.rest for value in self.pattern):
            raise ValueError("a rhythm needs at least one sounding value")
        return self

    def onsets_ms(self) -> list[float]:
        return [beats_to_ms(position, self.tempo) for position in onset_positions(self.pattern)]

    def score(self) -> Score:
        """The pattern notated on a percussion staff."""
        measures = [
            [
                ScoreNote(dur=value.dur, dots=value.dots, rest=True)
                if value.rest
                else ScoreNote(keys=["B4"], dur=value.dur, dots=value.dots)
                for value in measure
            ]
            for measure in split_measures(self.pattern, self.time)
        ]
        return Score(clef="percussion", time=self.time, measures=measures)


class RhythmParams(CamelModel):
    time: TimeStr = "4/4"
    tempo: int = Field(default=80, ge=40, le=160)
    measures: int = Field(default=1, ge=1, le=4)
    cells: list[CellStr] = Field(default_factory=lambda: ["q", "8-8", "h"], min_length=1)
    count_in_beats: int = Field(default=4, ge=1, le=8)

    @model_validator(mode="after")
    def _cells_can_fill_a_measure(self) -> Self:
        random_rhythm(Random(0), time=self.time, measures=self.measures, cells=self.cells)
        return self


# ---------------------------------------------------------------------- rhythm-tap


class RhythmTapGrading(CamelModel):
    tolerance_ms: int = Field(default=130, ge=30, le=400)
    pass_score: float = Field(default=0.8, gt=0, le=1)


class RhythmTapSpec(CamelModel):
    type: Literal["rhythm-tap"] = "rhythm-tap"
    prompt: L10nKey | None = None
    data: RhythmData
    grading: RhythmTapGrading = Field(default_factory=RhythmTapGrading)


class RhythmTapGenerator(GeneratorBase):
    type: Literal["rhythm-tap"] = "rhythm-tap"
    params: RhythmParams = Field(default_factory=RhythmParams)


class RhythmTap(ExerciseType[RhythmTapSpec, RhythmParams]):
    """A tap counts when it lands within `tolerance_ms` of a written onset.

    The exercise is passed at `pass_score`, not at a perfect score: nobody taps perfectly.
    """

    name = "rhythm-tap"
    spec_model = RhythmTapSpec
    generator_model = RhythmTapGenerator

    def public(self, spec: RhythmTapSpec, t: Translate) -> PublicExercise:
        data = spec.data
        return PublicExercise(
            type=self.name,
            prompt=Prompt(text=t(spec.prompt)),
            stimuli=[NotationStimulus(score=data.score())],
            response=TapResponse(
                tempo=data.tempo,
                time=data.time,
                count_in_beats=data.count_in_beats,
                beat=float(beat_length(data.time)),
                total_beats=float(total_beats(data.pattern)),
            ),
        )

    def solution(self, spec: RhythmTapSpec) -> AnswerModel:
        return OnsetsAnswer(onsets_ms=spec.data.onsets_ms())

    def grade(self, spec: RhythmTapSpec, answer: AnswerModel) -> Grade:
        taps = expect(answer, OnsetsAnswer).onsets_ms
        score, deviations = grade_onsets(spec.data.onsets_ms(), taps, spec.grading.tolerance_ms)
        return Grade(
            score=score,
            correct=score >= spec.grading.pass_score,
            details={"deviationsMs": deviations},
        )

    def generate(self, params: RhythmParams, rng: Random) -> RhythmTapSpec:
        pattern = random_rhythm(rng, time=params.time, measures=params.measures, cells=params.cells)
        data = RhythmData(
            time=params.time,
            tempo=params.tempo,
            pattern=pattern,
            count_in_beats=params.count_in_beats,
        )
        return RhythmTapSpec(data=data)


# ---------------------------------------------------------------- rhythm-dictation


class RhythmDictationData(RhythmData):
    # Values offered to the learner; by default exactly those the pattern uses.
    # What the learner builds the answer from; by default, the values of the pattern.
    palette: Annotated[list[RhythmValue], Widget("rhythm-palette")] | None = None
    max_plays: int = Field(default=3, ge=1, le=10)

    def offered(self) -> list[RhythmValue]:
        values = set(self.palette if self.palette is not None else self.pattern)
        return sorted(values, key=lambda v: (-total_beats([v]), v.rest))


class RhythmDictationSpec(CamelModel):
    type: Literal["rhythm-dictation"] = "rhythm-dictation"
    prompt: L10nKey | None = None
    data: RhythmDictationData


class RhythmDictationParams(RhythmParams):
    max_plays: int = Field(default=3, ge=1, le=10)


class RhythmDictationGenerator(GeneratorBase):
    type: Literal["rhythm-dictation"] = "rhythm-dictation"
    params: RhythmDictationParams = Field(default_factory=RhythmDictationParams)


class RhythmDictation(ExerciseType[RhythmDictationSpec, RhythmDictationParams]):
    name = "rhythm-dictation"
    spec_model = RhythmDictationSpec
    generator_model = RhythmDictationGenerator

    def public(self, spec: RhythmDictationSpec, t: Translate) -> PublicExercise:
        data = spec.data
        audio = rhythm_audio(
            data.pattern, tempo=data.tempo, time=data.time, count_in_beats=data.count_in_beats
        )
        return PublicExercise(
            type=self.name,
            prompt=Prompt(text=t(spec.prompt)),
            stimuli=[AudioStimulus(audio=audio, max_plays=data.max_plays)],
            response=RhythmBuilderResponse(
                palette=data.offered(),
                time=data.time,
                total_beats=float(total_beats(data.pattern)),
            ),
        )

    def solution(self, spec: RhythmDictationSpec) -> AnswerModel:
        return RhythmAnswer(pattern=spec.data.pattern)

    def grade(self, spec: RhythmDictationSpec, answer: AnswerModel) -> Grade:
        score = grade_rhythm_sequence(spec.data.pattern, expect(answer, RhythmAnswer).pattern)
        return Grade(score=score, correct=score == 1.0)

    def generate(self, params: RhythmDictationParams, rng: Random) -> RhythmDictationSpec:
        pattern = random_rhythm(rng, time=params.time, measures=params.measures, cells=params.cells)
        data = RhythmDictationData(
            time=params.time,
            tempo=params.tempo,
            pattern=pattern,
            count_in_beats=params.count_in_beats,
            palette=palette_from_cells(params.cells),
            max_plays=params.max_plays,
        )
        return RhythmDictationSpec(data=data)
