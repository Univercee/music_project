"""note-identify (read a note from the staff) and note-place (write a named note on the staff)."""

from __future__ import annotations

from random import Random
from typing import Literal, Self

from pydantic import Field, model_validator

from app.core.schema import CamelModel, L10nKey
from app.exercises.base import ExerciseType, Grade, Translate, expect
from app.exercises.generation import GeneratorBase
from app.exercises.graders import OctavePolicy, grade_choice, grade_pitch_set
from app.exercises.schema import (
    AnswerModel,
    ChoiceAnswer,
    ChoiceOption,
    ChoiceResponse,
    KeyboardResponse,
    NotationStimulus,
    NotesAnswer,
    Prompt,
    PublicExercise,
    Response,
    StaffResponse,
)
from app.music.notation import ClefStr, PitchStr, Score, ScoreNote
from app.music.pitch import LETTERS, Pitch, PitchClass, natural_range

# Spellings that exist but only confuse a beginner: E#, B#, Cb, Fb.
_AWKWARD = frozenset({("E", 1), ("B", 1), ("C", -1), ("F", -1)})


class NoteRangeParams(CamelModel):
    clef: ClefStr = "treble"
    range: tuple[PitchStr, PitchStr] = ("C4", "A5")
    accidentals: bool = False

    @model_validator(mode="after")
    def _range_is_ordered(self) -> Self:
        low, high = (Pitch.parse(p) for p in self.range)
        if low.diatonic_index > high.diatonic_index:
            raise ValueError("range must go from the lower to the higher note")
        return self

    def pick(self, rng: Random) -> Pitch:
        low, high = (Pitch.parse(p) for p in self.range)
        natural = rng.choice(natural_range(low, high))
        if not self.accidentals:
            return natural
        alters = [a for a in (-1, 0, 1) if (natural.letter, a) not in _AWKWARD]
        return Pitch(natural.letter, rng.choice(alters), natural.octave)


# ------------------------------------------------------------------- note-identify


class NoteIdentifyData(CamelModel):
    clef: ClefStr = "treble"
    note: PitchStr
    input: Literal["names", "keyboard"] = "names"


class NoteIdentifySpec(CamelModel):
    type: Literal["note-identify"] = "note-identify"
    prompt: L10nKey | None = None
    data: NoteIdentifyData


class NoteIdentifyParams(NoteRangeParams):
    input: Literal["names", "keyboard"] = "names"


class NoteIdentifyGenerator(GeneratorBase):
    type: Literal["note-identify"] = "note-identify"
    params: NoteIdentifyParams = Field(default_factory=NoteIdentifyParams)


class NoteIdentify(ExerciseType[NoteIdentifySpec, NoteIdentifyParams]):
    """The octave is never asked for: the learner names the note, not its register."""

    name = "note-identify"
    spec_model = NoteIdentifySpec
    generator_model = NoteIdentifyGenerator

    def public(self, spec: NoteIdentifySpec, t: Translate) -> PublicExercise:
        data = spec.data
        pitch = Pitch.parse(data.note)
        response: Response
        if data.input == "names":
            names = [PitchClass(letter, pitch.alter) for letter in LETTERS]
            response = ChoiceResponse(
                options=[ChoiceOption(id=str(name), music=f"note:{name}") for name in names]
            )
        else:
            response = KeyboardResponse(low="C4", high="B4")
        score = Score(clef=data.clef, measures=[[ScoreNote(keys=[data.note], dur="w")]])
        return PublicExercise(
            type=self.name,
            prompt=Prompt(text=t(spec.prompt)),
            stimuli=[NotationStimulus(score=score)],
            response=response,
        )

    def solution(self, spec: NoteIdentifySpec) -> AnswerModel:
        pitch = Pitch.parse(spec.data.note)
        if spec.data.input == "names":
            return ChoiceAnswer(selected=[str(pitch.pitch_class)])
        return NotesAnswer(notes=[str(Pitch.from_midi(60 + pitch.midi % 12))])

    def grade(self, spec: NoteIdentifySpec, answer: AnswerModel) -> Grade:
        pitch = Pitch.parse(spec.data.note)
        if spec.data.input == "names":
            selected = expect(answer, ChoiceAnswer).selected
            score = grade_choice([str(pitch.pitch_class)], selected)
        else:
            given = [Pitch.parse(note) for note in expect(answer, NotesAnswer).notes]
            matches = grade_pitch_set([pitch], given, enharmonic="equivalent", octave="ignore")
            score = 1.0 if len(given) == 1 and matches == 1.0 else 0.0
        return Grade(score=score, correct=score == 1.0)

    def generate(self, params: NoteIdentifyParams, rng: Random) -> NoteIdentifySpec:
        data = NoteIdentifyData(clef=params.clef, note=str(params.pick(rng)), input=params.input)
        return NoteIdentifySpec(data=data)


# ---------------------------------------------------------------------- note-place


class NotePlaceData(CamelModel):
    clef: ClefStr = "treble"
    note: PitchStr
    # Show the accidental toolbar even for a natural note, so that it is not a hint.
    accidentals: bool = False


class NotePlaceGrading(CamelModel):
    octave: OctavePolicy = "strict"


class NotePlaceSpec(CamelModel):
    type: Literal["note-place"] = "note-place"
    prompt: L10nKey | None = None
    data: NotePlaceData
    grading: NotePlaceGrading = Field(default_factory=NotePlaceGrading)


class NotePlaceParams(NoteRangeParams):
    octave: OctavePolicy = "strict"


class NotePlaceGenerator(GeneratorBase):
    type: Literal["note-place"] = "note-place"
    params: NotePlaceParams = Field(default_factory=NotePlaceParams)


class NotePlace(ExerciseType[NotePlaceSpec, NotePlaceParams]):
    name = "note-place"
    spec_model = NotePlaceSpec
    generator_model = NotePlaceGenerator

    def public(self, spec: NotePlaceSpec, t: Translate) -> PublicExercise:
        pitch = Pitch.parse(spec.data.note)
        named = pitch if spec.grading.octave == "strict" else pitch.pitch_class
        return PublicExercise(
            type=self.name,
            prompt=Prompt(text=t(spec.prompt), params={"note": f"note:{named}"}),
            response=StaffResponse(
                mode="single",
                clef=spec.data.clef,
                accidentals=spec.data.accidentals or pitch.alter != 0,
            ),
        )

    def solution(self, spec: NotePlaceSpec) -> AnswerModel:
        return NotesAnswer(notes=[spec.data.note])

    def grade(self, spec: NotePlaceSpec, answer: AnswerModel) -> Grade:
        given = [Pitch.parse(note) for note in expect(answer, NotesAnswer).notes]
        matches = grade_pitch_set([Pitch.parse(spec.data.note)], given, octave=spec.grading.octave)
        score = 1.0 if len(given) == 1 and matches == 1.0 else 0.0
        return Grade(score=score, correct=score == 1.0)

    def generate(self, params: NotePlaceParams, rng: Random) -> NotePlaceSpec:
        data = NotePlaceData(
            clef=params.clef, note=str(params.pick(rng)), accidentals=params.accidentals
        )
        return NotePlaceSpec(data=data, grading=NotePlaceGrading(octave=params.octave))
