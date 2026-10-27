"""theory-choice: a question with fixed options, optionally about a notated or sounding example."""

from __future__ import annotations

from typing import Annotated, Any, Literal, Self

from pydantic import Field, model_validator

from app.core.schema import CamelModel, L10nKey
from app.exercises.audio import sequence_audio
from app.exercises.base import ExerciseType, Grade, Translate, expect
from app.exercises.graders import grade_choice
from app.exercises.schema import (
    AnswerModel,
    AudioStimulus,
    ChoiceAnswer,
    ChoiceOption,
    ChoiceResponse,
    MusicToken,
    NotationStimulus,
    Prompt,
    PublicExercise,
    Stimulus,
)
from app.music.notation import PitchStr, Widget
from app.music.pitch import Pitch


class ChoiceOptionSpec(CamelModel):
    # How the solution names the option. Nobody needs to see it: the editor names
    # options by their place and makes the id of a new one itself.
    id: Annotated[str, Widget("option-id")] = Field(pattern=r"^[A-Za-z0-9_#-]+$", max_length=32)
    text: L10nKey | None = None
    music: MusicToken | None = None

    @model_validator(mode="after")
    def _exactly_one_label(self) -> Self:
        if (self.text is None) == (self.music is None):
            raise ValueError("an option needs either `text` or `music`")
        return self


class AudioSequenceStimulus(CamelModel):
    """Authoring shorthand: groups of notes played one after another, a beat each."""

    kind: Literal["audio"] = "audio"
    sequence: list[list[PitchStr]] = Field(min_length=1, max_length=32)
    tempo: int = Field(default=80, ge=30, le=240)
    max_plays: int | None = Field(default=None, ge=1)


StimulusSpec = Annotated[NotationStimulus | AudioSequenceStimulus, Field(discriminator="kind")]


class TheoryChoiceData(CamelModel):
    stimulus: StimulusSpec | None = None
    options: list[ChoiceOptionSpec] = Field(min_length=2, max_length=8)
    multiple: bool = False


class ChoiceSolution(CamelModel):
    # Ids of the right options: the editor offers the options of the question.
    correct: Annotated[list[str], Widget("option-ids")] = Field(min_length=1)


class TheoryChoiceSpec(CamelModel):
    type: Literal["theory-choice"] = "theory-choice"
    prompt: L10nKey
    data: TheoryChoiceData
    solution: ChoiceSolution

    @model_validator(mode="after")
    def _solution_matches_options(self) -> Self:
        ids = [option.id for option in self.data.options]
        if len(set(ids)) != len(ids):
            raise ValueError("option ids must be unique")
        if not set(self.solution.correct) <= set(ids):
            raise ValueError("solution refers to an unknown option")
        if not self.data.multiple and len(self.solution.correct) != 1:
            raise ValueError("a single-choice question needs exactly one correct option")
        return self


class TheoryChoice(ExerciseType[TheoryChoiceSpec, Any]):
    name = "theory-choice"
    spec_model = TheoryChoiceSpec

    def public(self, spec: TheoryChoiceSpec, t: Translate) -> PublicExercise:
        stimuli: list[Stimulus] = []
        stimulus = spec.data.stimulus
        if isinstance(stimulus, NotationStimulus):
            stimuli.append(stimulus)
        elif isinstance(stimulus, AudioSequenceStimulus):
            steps = [[Pitch.parse(note) for note in group] for group in stimulus.sequence]
            stimuli.append(
                AudioStimulus(
                    audio=sequence_audio(steps, tempo=stimulus.tempo),
                    max_plays=stimulus.max_plays,
                )
            )
        options = [
            ChoiceOption(id=option.id, text=t(option.text), music=option.music)
            for option in spec.data.options
        ]
        return PublicExercise(
            type=self.name,
            prompt=Prompt(text=t(spec.prompt)),
            stimuli=stimuli,
            response=ChoiceResponse(options=options, multiple=spec.data.multiple),
        )

    def solution(self, spec: TheoryChoiceSpec) -> AnswerModel:
        return ChoiceAnswer(selected=spec.solution.correct)

    def grade(self, spec: TheoryChoiceSpec, answer: AnswerModel) -> Grade:
        score = grade_choice(spec.solution.correct, expect(answer, ChoiceAnswer).selected)
        return Grade(score=score, correct=score == 1.0)
