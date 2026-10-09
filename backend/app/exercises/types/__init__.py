"""All exercise types.

Adding a type: write its module here, then add its plugin to `ALL_TYPES`, its spec to
`ExerciseSpec` and, if it has a generator, its generator model to `GeneratorSpec`.
"""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import Field

from app.exercises.base import ExerciseType
from app.exercises.types.build import (
    ChordBuild,
    ChordBuildGenerator,
    ChordBuildSpec,
    IntervalBuild,
    IntervalBuildGenerator,
    IntervalBuildSpec,
)
from app.exercises.types.choice import TheoryChoice, TheoryChoiceSpec
from app.exercises.types.dictation import (
    MelodicDictation,
    MelodicDictationGenerator,
    MelodicDictationSpec,
)
from app.exercises.types.ear import (
    ChordEar,
    ChordEarGenerator,
    ChordEarSpec,
    IntervalEar,
    IntervalEarGenerator,
    IntervalEarSpec,
    ScaleEar,
    ScaleEarGenerator,
    ScaleEarSpec,
)
from app.exercises.types.notes import (
    NoteIdentify,
    NoteIdentifyGenerator,
    NoteIdentifySpec,
    NotePlace,
    NotePlaceGenerator,
    NotePlaceSpec,
)
from app.exercises.types.rhythm import (
    RhythmDictation,
    RhythmDictationGenerator,
    RhythmDictationSpec,
    RhythmTap,
    RhythmTapGenerator,
    RhythmTapSpec,
)

ALL_TYPES: tuple[ExerciseType[Any, Any], ...] = (
    TheoryChoice(),
    NoteIdentify(),
    NotePlace(),
    IntervalBuild(),
    ChordBuild(),
    IntervalEar(),
    ChordEar(),
    ScaleEar(),
    MelodicDictation(),
    RhythmTap(),
    RhythmDictation(),
)

ExerciseSpecModel = (
    TheoryChoiceSpec
    | NoteIdentifySpec
    | NotePlaceSpec
    | IntervalBuildSpec
    | ChordBuildSpec
    | IntervalEarSpec
    | ChordEarSpec
    | ScaleEarSpec
    | MelodicDictationSpec
    | RhythmTapSpec
    | RhythmDictationSpec
)
ExerciseSpec = Annotated[ExerciseSpecModel, Field(discriminator="type")]

GeneratorSpecModel = (
    NoteIdentifyGenerator
    | NotePlaceGenerator
    | IntervalBuildGenerator
    | ChordBuildGenerator
    | IntervalEarGenerator
    | ChordEarGenerator
    | ScaleEarGenerator
    | MelodicDictationGenerator
    | RhythmTapGenerator
    | RhythmDictationGenerator
)
GeneratorSpec = Annotated[GeneratorSpecModel, Field(discriminator="type")]
