"""melodic-dictation: hear a melody and write its notes. The rhythm is given, pitches are asked."""

from __future__ import annotations

from random import Random
from typing import Literal, Self, cast

from pydantic import Field, model_validator

from app.core.schema import CamelModel, L10nKey
from app.exercises.audio import score_audio
from app.exercises.base import ExerciseType, Grade, Translate, expect
from app.exercises.generation import GeneratorBase, random_rhythm
from app.exercises.graders import EnharmonicPolicy, grade_note_sequence
from app.exercises.schema import (
    AnswerModel,
    AudioStimulus,
    NotesAnswer,
    Prompt,
    PublicExercise,
    StaffResponse,
)
from app.music.harmony import diatonic_range, key_alterations
from app.music.notation import (
    CellStr,
    ClefStr,
    KeyStr,
    PitchStr,
    RhythmValue,
    Score,
    ScoreNote,
    TimeStr,
)
from app.music.pitch import Pitch, PitchClass
from app.music.rhythm import split_measures


class MelodicDictationData(CamelModel):
    score: Score
    tempo: int = Field(default=72, ge=30, le=240)
    max_plays: int = Field(default=3, ge=1, le=10)
    give_first: bool = True

    @model_validator(mode="after")
    def _is_a_single_voice_melody(self) -> Self:
        if self.score.clef == "percussion" or self.score.time is None:
            raise ValueError("a dictation needs a pitched clef and a time signature")
        sounding = [note for note in self.score.notes() if not note.rest]
        if len(sounding) < 2 or any(len(note.keys) != 1 for note in sounding):
            raise ValueError("a dictation melody is at least two single notes")
        return self

    def melody(self) -> list[Pitch]:
        return [Pitch.parse(note.keys[0]) for note in self.score.notes() if not note.rest]


class DictationGrading(CamelModel):
    enharmonic: EnharmonicPolicy = "strict"


class MelodicDictationSpec(CamelModel):
    type: Literal["melodic-dictation"] = "melodic-dictation"
    prompt: L10nKey | None = None
    data: MelodicDictationData
    grading: DictationGrading = Field(default_factory=DictationGrading)


class MelodicDictationParams(CamelModel):
    clef: ClefStr = "treble"
    key: KeyStr = "C"
    time: TimeStr = "4/4"
    tempo: int = Field(default=72, ge=30, le=240)
    measures: int = Field(default=1, ge=1, le=4)
    range: tuple[PitchStr, PitchStr] = ("C4", "C5")
    max_leap: int = Field(default=2, ge=1, le=7, description="Largest step, in scale degrees")
    cells: list[CellStr] = Field(default_factory=lambda: ["q"], min_length=1)
    give_first: bool = True
    max_plays: int = Field(default=3, ge=1, le=10)

    def pool(self) -> list[Pitch]:
        low, high = (Pitch.parse(p) for p in self.range)
        return diatonic_range(self.key, low, high)

    def tonic(self) -> PitchClass:
        return PitchClass.parse(self.key.removesuffix("m"))

    @model_validator(mode="after")
    def _range_holds_the_tonic(self) -> Self:
        if not any(pitch.letter == self.tonic().letter for pitch in self.pool()):
            raise ValueError("range must contain the tonic of the key")
        return self


class MelodicDictationGenerator(GeneratorBase):
    type: Literal["melodic-dictation"] = "melodic-dictation"
    params: MelodicDictationParams = Field(default_factory=MelodicDictationParams)


class MelodicDictation(ExerciseType[MelodicDictationSpec, MelodicDictationParams]):
    name = "melodic-dictation"
    spec_model = MelodicDictationSpec
    generator_model = MelodicDictationGenerator

    def public(self, spec: MelodicDictationSpec, t: Translate) -> PublicExercise:
        data = spec.data
        score = data.score
        melody = data.melody()
        alterations = key_alterations(score.key)
        response = StaffResponse(
            mode="sequence",
            clef=cast(ClefStr, score.clef),
            key=score.key,
            key_alterations={letter: alter for letter, alter in alterations.items() if alter},
            time=score.time,
            fixed=[str(melody[0])] if data.give_first else [],
            measures=[
                [RhythmValue(dur=note.dur, dots=note.dots, rest=note.rest) for note in measure]
                for measure in score.measures
            ],
            accidentals=any(pitch.alter != alterations[pitch.letter] for pitch in melody),
        )
        return PublicExercise(
            type=self.name,
            prompt=Prompt(text=t(spec.prompt)),
            stimuli=[
                AudioStimulus(audio=score_audio(score, tempo=data.tempo), max_plays=data.max_plays)
            ],
            response=response,
        )

    def solution(self, spec: MelodicDictationSpec) -> AnswerModel:
        return NotesAnswer(notes=[str(pitch) for pitch in spec.data.melody()])

    def grade(self, spec: MelodicDictationSpec, answer: AnswerModel) -> Grade:
        given = [Pitch.parse(note) for note in expect(answer, NotesAnswer).notes]
        score, marks = grade_note_sequence(
            spec.data.melody(),
            given,
            enharmonic=spec.grading.enharmonic,
            skip=1 if spec.data.give_first else 0,
        )
        return Grade(score=score, correct=score == 1.0, details={"marks": marks})

    def generate(self, params: MelodicDictationParams, rng: Random) -> MelodicDictationSpec:
        rhythm = random_rhythm(rng, time=params.time, measures=params.measures, cells=params.cells)
        pool = params.pool()
        tonics = [i for i, pitch in enumerate(pool) if pitch.letter == params.tonic().letter]
        length = sum(not value.rest for value in rhythm)

        # A random walk through the scale that starts and ends on the tonic.
        walk = [rng.choice(tonics)]
        while len(walk) < length:
            moves = [
                step
                for step in range(-params.max_leap, params.max_leap + 1)
                if step != 0 and 0 <= walk[-1] + step < len(pool)
            ]
            walk.append(walk[-1] + rng.choice(moves))
        walk[-1] = min(tonics, key=lambda i: (abs(i - walk[-2]), i))

        pitches = iter(walk)
        measures = [
            [
                ScoreNote(dur=value.dur, dots=value.dots, rest=True)
                if value.rest
                else ScoreNote(keys=[str(pool[next(pitches)])], dur=value.dur, dots=value.dots)
                for value in measure
            ]
            for measure in split_measures(rhythm, params.time)
        ]
        data = MelodicDictationData(
            score=Score(clef=params.clef, key=params.key, time=params.time, measures=measures),
            tempo=params.tempo,
            max_plays=params.max_plays,
            give_first=params.give_first,
        )
        return MelodicDictationSpec(data=data)
