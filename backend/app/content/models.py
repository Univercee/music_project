"""The authored shape of content JSON. These models are the single source of the schema:
JSON Schema for editors and CI is exported from them (scripts/export_schemas.py).

Text is never written inline. Every `L10nKey` field holds a key into the i18n bundle
that sits next to the file (i18n/<locale>.json), so structure and music data are
written once and translations can be added without touching them.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from app.core.schema import CamelModel, L10nKey, Slug
from app.exercises.types import ExerciseSpec, GeneratorSpec
from app.music.notation import PitchStr, Score

# ----------------------------------------------------------------------- theory blocks


class MarkdownBlock(CamelModel):
    """Running text. Markdown, with music tokens such as {{interval:m3}}."""

    type: Literal["markdown"]
    text: L10nKey


class CalloutBlock(CamelModel):
    type: Literal["callout"]
    variant: Literal["info", "tip", "warning"] = "info"
    text: L10nKey


class NotationBlock(CamelModel):
    type: Literal["notation"]
    score: Score
    playable: bool = False
    tempo: int = Field(default=80, ge=30, le=240)
    caption: L10nKey | None = None


class AudioBlock(CamelModel):
    """A sound example: groups of notes played one after another, a beat each."""

    type: Literal["audio"]
    sequence: list[list[PitchStr]] = Field(min_length=1, max_length=32)
    tempo: int = Field(default=80, ge=30, le=240)
    caption: L10nKey | None = None


class KeyboardBlock(CamelModel):
    """A piano keyboard with highlighted keys."""

    type: Literal["keyboard"]
    low: PitchStr = "C4"
    high: PitchStr = "B4"
    highlight: list[PitchStr] = Field(default_factory=list)
    labels: bool = True
    caption: L10nKey | None = None


Block = Annotated[
    MarkdownBlock | CalloutBlock | NotationBlock | AudioBlock | KeyboardBlock,
    Field(discriminator="type"),
]

# ------------------------------------------------------------------------------- items


class ItemSource(CamelModel):
    """Either one authored exercise or a generator producing several."""

    exercise: ExerciseSpec | None = None
    generator: GeneratorSpec | None = None

    @model_validator(mode="after")
    def _exactly_one_source(self) -> Self:
        if (self.exercise is None) == (self.generator is None):
            raise ValueError("give exactly one of `exercise` and `generator`")
        return self

    def item_count(self) -> int:
        return self.generator.count if self.generator is not None else 1


class Assessment(CamelModel):
    """A graded set of exercises: the test after a lesson or the check after a topic."""

    pass_score: float = Field(default=0.8, gt=0, le=1)
    # immediate: each answer is marked at once; on_finish: results appear after finishing.
    feedback: Literal["immediate", "on_finish"] = "on_finish"
    shuffle: bool = False
    # The exercises of practice are part of it too: for a lesson's test, those of the
    # lesson's practice steps; for a topic's check, those of its lessons. They are taken
    # as the lessons have them when an attempt starts (see attempts/builder.py).
    include_practice: bool = False
    items: list[ItemSource] = Field(default_factory=list, max_length=40)

    @model_validator(mode="after")
    def _has_exercises(self) -> Self:
        if not self.items and not self.include_practice:
            raise ValueError("give `items`, or set `includePractice`")
        return self

    def item_count(self) -> int:
        """Its own exercises; practice it includes is counted by whoever knows the lessons."""
        return sum(item.item_count() for item in self.items)


# ------------------------------------------------------------------------------- steps


class TheoryStep(CamelModel):
    id: Slug
    kind: Literal["theory"]
    title: L10nKey | None = None
    blocks: list[Block] = Field(min_length=1)


class PracticeStep(ItemSource):
    """Ungraded practice inside a lesson, with immediate feedback."""

    id: Slug
    kind: Literal["practice"]
    title: L10nKey | None = None


Step = Annotated[TheoryStep | PracticeStep, Field(discriminator="kind")]

# ------------------------------------------------------------------------- course tree


class ContentFile(CamelModel):
    """Lets authors point an editor at the schema: "$schema": "../schemas/....json"."""

    schema_ref: str | None = Field(default=None, alias="$schema", exclude=True)


class Lesson(ContentFile):
    id: Slug
    title: L10nKey
    description: L10nKey | None = None
    # Kept so that documents that still give it load; nothing shows it any more.
    estimated_minutes: int | None = Field(default=None, ge=1, le=240)
    steps: list[Step] = Field(min_length=1)
    test: Assessment
    # Ids are never deleted or reused, because saved progress refers to them.
    # A lesson that leaves the course is retired instead.
    retired: bool = False

    @model_validator(mode="after")
    def _step_ids_are_unique(self) -> Self:
        ids = [step.id for step in self.steps]
        if len(set(ids)) != len(ids):
            raise ValueError("step ids must be unique within a lesson")
        return self

    def step(self, step_id: str) -> TheoryStep | PracticeStep | None:
        return next((step for step in self.steps if step.id == step_id), None)


def practice_count(lessons: Iterable[Lesson]) -> int:
    """How many exercises the practice steps of these lessons deal."""
    return sum(
        step.item_count()
        for lesson in lessons
        for step in lesson.steps
        if isinstance(step, PracticeStep)
    )


class Topic(ContentFile):
    id: Slug
    title: L10nKey
    description: L10nKey | None = None
    # May be empty while the topic is being built; see validation.find_problems.
    lessons: list[Slug] = Field(default_factory=list)
    check: Assessment
    retired: bool = False


class Course(ContentFile):
    id: Slug
    title: L10nKey
    locales: list[str] = Field(min_length=1)
    default_locale: str
    # sequential: each lesson opens after the previous test is passed; free: all open.
    unlock: Literal["sequential", "free"] = "sequential"
    # May be empty while the course is being built.
    topics: list[Slug] = Field(default_factory=list)

    @model_validator(mode="after")
    def _default_locale_is_listed(self) -> Self:
        if self.default_locale not in self.locales:
            raise ValueError("defaultLocale must be one of locales")
        return self


# ---------------------------------------------------------------------------- glossary


class NoteNaming(CamelModel):
    """How notes are named in one system (letters or solfege syllables) in one language."""

    names: dict[Literal["C", "D", "E", "F", "G", "A", "B"], str]
    accidentals: dict[Literal["#", "b", "##", "bb"], str]
    # Combines a name with an accidental, e.g. "{note}{acc}" or "{note}-{acc}".
    pattern: str

    @model_validator(mode="after")
    def _is_complete(self) -> Self:
        if len(self.names) != 7 or len(self.accidentals) != 4:
            raise ValueError("all seven note names and four accidentals are required")
        if "{note}" not in self.pattern or "{acc}" not in self.pattern:
            raise ValueError("pattern must contain {note} and {acc}")
        return self


# Another way a term is written in running text: an inflection, a plural, a symbol.
# A "*" after a word stands for a short ending: "тональност*" covers "тональности",
# "мал* терци*" covers "малой терции".
TermForm = Annotated[str, Field(min_length=1, max_length=60, pattern=r"^[^*\s]+\*?( [^*\s]+\*?)*$")]
TermCategory = Literal["notation", "accidentals", "rhythm", "pitch", "harmony"]


class Term(CamelModel):
    name: str
    short: str | None = None
    # What it is, in a sentence or two: shown in the glossary and in hints over the term.
    definition: str | None = None
    forms: list[TermForm] = Field(default_factory=list)


class GlossaryEntry(Term):
    """A word of music theory that is not an interval, chord, scale or note value:
    the staff, a clef, the sharp sign. Texts refer to it as {{term:<id>}}."""

    definition: str = Field(min_length=1)
    category: TermCategory


class Glossary(ContentFile):
    """Musical terminology of one language: the single source for every term shown to learners."""

    default_naming: Literal["letters", "solfege"]
    notes: dict[Literal["letters", "solfege"], NoteNaming]
    # Combines a note name with its octave: "{note}{number}" or "{note} {octave}".
    octave_pattern: str
    octaves: dict[str, str]
    intervals: dict[str, Term]
    chords: dict[str, Term]
    scales: dict[str, Term]
    durations: dict[str, Term]
    # Absent from glossaries stored before terms existed: they still load.
    terms: dict[Slug, GlossaryEntry] = Field(default_factory=dict)
