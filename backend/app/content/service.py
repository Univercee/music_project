"""Read access to loaded content, and its localized projection for the API.

Two things can be loaded: a course (`CourseContent`) and a lesson that stands
alone (`LessonContent`). Both answer the same questions about the lessons they
hold, so whatever works with a lesson (the player, practice, tests) does not care
which of the two it came from.

Both speak in addresses (`content.address`): a lesson is asked for, and named in
what is returned, as `author/course/lesson`. The documents underneath use the last
part alone, as the files of a content directory do; the conversion is here and
nowhere above.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import assert_never

from pydantic import ValidationError

from app.content.address import within
from app.content.catalog_store import LESSON_DOCUMENT, standalone_i18n_path
from app.content.models import (
    Assessment,
    AudioBlock,
    Block,
    CalloutBlock,
    Glossary,
    KeyboardBlock,
    Lesson,
    MarkdownBlock,
    NotationBlock,
    PracticeStep,
    TheoryStep,
    Topic,
    practice_count,
)
from app.content.repository import ContentBundle, ContentError, Documents, content_version
from app.content.schemas import (
    AssessmentInfo,
    AudioBlockOut,
    BlockOut,
    CalloutBlockOut,
    CourseOut,
    KeyboardBlockOut,
    LessonOut,
    LessonSummary,
    MarkdownBlockOut,
    NotationBlockOut,
    PracticeStepOut,
    StepOut,
    TheoryStepOut,
    TopicOut,
)
from app.core.errors import NotFoundError
from app.exercises.audio import score_audio, sequence_audio
from app.exercises.base import Translate
from app.music.pitch import Pitch


@dataclass(frozen=True, slots=True)
class TopicStructure:
    id: str
    lessons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CourseStructure:
    """The bare shape of the course, which is all the unlock policy needs."""

    unlock: str
    topics: tuple[TopicStructure, ...]


# locale -> key -> text
Texts = dict[str, dict[str, str]]


class _Localized:
    """Texts in several languages, with one of them to fall back on."""

    locales: tuple[str, ...]
    default_locale: str

    def messages(self, bundle_id: str) -> Texts:
        """The texts of one document ("course", "topic:<address>", "lesson:<address>"),
        per language."""
        raise NotImplementedError

    def resolve_locale(self, lang: str | None) -> str:
        """Map a requested language ("ru", "zh-CN", "fr") to a locale the content has."""
        if lang:
            if lang in self.locales:
                return lang
            base = lang.split("-")[0].lower()
            if base in self.locales:
                return base
        return self.default_locale

    def translator(self, bundle_id: str, locale: str, *, keep_missing: bool = True) -> Translate:
        """Look keys up in one bundle, falling back to the default locale.

        A key with no text at all is returned as is, which makes the gap visible, or
        as None with `keep_missing=False`. Attempts use the latter: their snapshot
        may hold a key that an edit has since removed, and the client then shows its
        default wording instead of a bare key.
        """
        bundle = self.messages(bundle_id)
        primary = bundle.get(locale, {})
        fallback = bundle.get(self.default_locale, {})

        def translate(key: str | None) -> str | None:
            if key is None:
                return None
            return primary.get(key) or fallback.get(key) or (key if keep_missing else None)

        return translate


class CourseContent(_Localized):
    """Read access to one loaded, immutable version of a course."""

    def __init__(self, bundle: ContentBundle, course_id: str | None = None) -> None:
        self._bundle = bundle
        # The address of the course. Without one (a content directory that is not
        # stored anywhere) the course goes by the id its own document gives it.
        self.id = course_id or bundle.course.id
        self._prefix = f"{self.id}/"
        self.version = bundle.version
        self.locales = tuple(bundle.course.locales)
        self.default_locale = bundle.course.default_locale

    @property
    def bundle(self) -> ContentBundle:
        return self._bundle

    @property
    def glossaries(self) -> dict[str, Glossary]:
        return self._bundle.glossaries

    def _local(self, address: str) -> str | None:
        """The name the documents use for what this address names, if it is in this course."""
        if not address.startswith(self._prefix):
            return None
        return address[len(self._prefix) :]

    def messages(self, bundle_id: str) -> Texts:
        kind, _, address = bundle_id.partition(":")
        if not address:
            return self._bundle.messages.get(kind, {})
        return self._bundle.messages.get(f"{kind}:{self._local(address)}", {})

    # ---------------------------------------------------------------------- raw access

    def lesson(self, lesson_id: str) -> Lesson:
        try:
            return self._bundle.lessons[self._local(lesson_id) or ""]
        except KeyError:
            raise NotFoundError(f"unknown lesson: {lesson_id}", code="lesson_not_found") from None

    def topic(self, topic_id: str) -> Topic:
        try:
            return self._bundle.topics[self._local(topic_id) or ""]
        except KeyError:
            raise NotFoundError(f"unknown topic: {topic_id}", code="topic_not_found") from None

    def topic_of(self, lesson_id: str) -> str:
        self.lesson(lesson_id)
        return within(self.id, self._bundle.lesson_topic[self._local(lesson_id) or ""])

    def structure(self, *, include_retired: bool = False) -> CourseStructure:
        """Topics and lessons in order. Retired ones are what learners no longer see, and so
        is a topic with no lesson to show yet: it is being written."""
        topics = (
            TopicStructure(
                id=within(self.id, topic_slug),
                lessons=tuple(
                    within(self.id, lesson_slug)
                    for lesson_slug in topic.lessons
                    if include_retired or not self._bundle.lessons[lesson_slug].retired
                ),
            )
            for topic_slug, topic in self._bundle.topics.items()
            if include_retired or not topic.retired
        )
        shown = tuple(topic for topic in topics if include_retired or topic.lessons)
        return CourseStructure(unlock=self._bundle.course.unlock, topics=shown)

    # ------------------------------------------------------------------- projections

    def course_out(self, locale: str) -> CourseOut:
        course = self._bundle.course
        topics: list[TopicOut] = []
        for structure in self.structure().topics:
            topic = self.topic(structure.id)
            t = self.translator(f"topic:{structure.id}", locale)
            topics.append(
                TopicOut(
                    id=structure.id,
                    title=t(topic.title) or topic.id,
                    description=t(topic.description),
                    lessons=[
                        self._lesson_summary(lesson_id, locale) for lesson_id in structure.lessons
                    ],
                    check=_assessment_info(
                        topic.check, [self.lesson(lesson_id) for lesson_id in structure.lessons]
                    ),
                )
            )
        return CourseOut(
            id=self.id,
            title=self.translator("course", locale)(course.title) or course.id,
            content_version=self.version,
            locale=locale,
            locales=list(self.locales),
            unlock=course.unlock,
            topics=topics,
        )

    def lesson_out(self, lesson_id: str, locale: str) -> LessonOut:
        return _lesson_out(
            lesson_id,
            self.lesson(lesson_id),
            self.translator(f"lesson:{lesson_id}", locale),
            course_id=self.id,
            topic_id=self.topic_of(lesson_id),
        )

    def _lesson_summary(self, lesson_id: str, locale: str) -> LessonSummary:
        lesson = self.lesson(lesson_id)
        t = self.translator(f"lesson:{lesson_id}", locale)
        return LessonSummary(
            id=lesson_id,
            title=t(lesson.title) or lesson.id,
            description=t(lesson.description),
            step_count=len(lesson.steps),
        )


class LessonContent(_Localized):
    """Read access to one loaded, immutable version of a lesson that stands alone."""

    def __init__(
        self,
        lesson: Lesson,
        texts: Texts,
        *,
        lesson_id: str | None = None,
        locales: tuple[str, ...],
        default_locale: str,
        glossaries: dict[str, Glossary],
        version: str,
    ) -> None:
        self._lesson = lesson
        self._texts = texts
        # Its address; a draft that is not stored yet goes by the id in its document.
        self.id = lesson_id or lesson.id
        self.version = version
        self.locales = locales
        self.default_locale = default_locale
        self.glossaries = glossaries

    @property
    def texts(self) -> Texts:
        return self._texts

    def messages(self, bundle_id: str) -> Texts:
        return self._texts if bundle_id == f"lesson:{self.id}" else {}

    def lesson(self, lesson_id: str) -> Lesson:
        if lesson_id != self.id:
            raise NotFoundError(f"unknown lesson: {lesson_id}", code="lesson_not_found")
        return self._lesson

    def topic(self, topic_id: str) -> Topic:
        raise NotFoundError(f"unknown topic: {topic_id}", code="topic_not_found")

    def lesson_out(self, lesson_id: str, locale: str) -> LessonOut:
        return _lesson_out(
            lesson_id,
            self.lesson(lesson_id),
            self.translator(f"lesson:{lesson_id}", locale),
            course_id=None,
            topic_id=None,
        )


# Whatever holds a lesson: its course, or the lesson itself when it stands alone.
Scope = CourseContent | LessonContent


def load_lesson(
    documents: Documents,
    *,
    lesson_id: str | None = None,
    locales: tuple[str, ...],
    default_locale: str,
    glossaries: dict[str, Glossary],
    glossary_documents: Documents,
) -> LessonContent:
    """Build a standalone lesson from its documents ("lesson.json", "i18n/<locale>.json").

    `lesson_id` is its address, when it is stored at one.
    """
    if not locales or default_locale not in locales:
        raise ContentError("lesson: the default language must be one of its languages")
    missing = [locale for locale in locales if locale not in glossaries]
    if missing:
        raise ContentError(f"lesson: no glossary for {', '.join(missing)}")
    try:
        lesson = Lesson.model_validate(documents.get(LESSON_DOCUMENT))
    except ValidationError as exc:
        raise ContentError(
            [
                f"{LESSON_DOCUMENT}: {'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
                for error in exc.errors()
            ]
        ) from exc
    texts: Texts = {}
    for locale in locales:
        bundle = documents.get(standalone_i18n_path(locale), {})
        if not isinstance(bundle, dict) or not all(
            isinstance(key, str) and isinstance(value, str) for key, value in bundle.items()
        ):
            raise ContentError(f"{standalone_i18n_path(locale)}: expected a flat object of strings")
        texts[locale] = bundle
    used = {locale: glossary_documents.get(f"glossary/{locale}.json") for locale in locales}
    return LessonContent(
        lesson,
        texts,
        lesson_id=lesson_id,
        locales=locales,
        default_locale=default_locale,
        glossaries={locale: glossaries[locale] for locale in locales},
        version=content_version({**documents, "glossaries": used}),
    )


def _lesson_out(
    lesson_id: str, lesson: Lesson, t: Translate, *, course_id: str | None, topic_id: str | None
) -> LessonOut:
    steps: list[StepOut] = []
    for step in lesson.steps:
        if isinstance(step, TheoryStep):
            steps.append(
                TheoryStepOut(
                    id=step.id,
                    title=t(step.title),
                    blocks=[_block_out(block, t) for block in step.blocks],
                )
            )
        elif isinstance(step, PracticeStep):
            steps.append(
                PracticeStepOut(id=step.id, title=t(step.title), item_count=step.item_count())
            )
        else:
            assert_never(step)
    return LessonOut(
        id=lesson_id,
        course_id=course_id,
        topic_id=topic_id,
        title=t(lesson.title) or lesson.id,
        description=t(lesson.description),
        steps=steps,
        test=_assessment_info(lesson.test, [lesson]),
    )


def _assessment_info(assessment: Assessment, lessons: Sequence[Lesson]) -> AssessmentInfo:
    """`lessons`: those whose practice it takes in, if it does (see Assessment)."""
    included = practice_count(lessons) if assessment.include_practice else 0
    return AssessmentInfo(
        item_count=assessment.item_count() + included, pass_score=assessment.pass_score
    )


def _block_out(block: Block, t: Translate) -> BlockOut:
    if isinstance(block, MarkdownBlock):
        return MarkdownBlockOut(text=t(block.text) or "")
    if isinstance(block, CalloutBlock):
        return CalloutBlockOut(variant=block.variant, text=t(block.text) or "")
    if isinstance(block, NotationBlock):
        audio = score_audio(block.score, tempo=block.tempo) if block.playable else None
        return NotationBlockOut(score=block.score, audio=audio, caption=t(block.caption))
    if isinstance(block, AudioBlock):
        steps = [[Pitch.parse(note) for note in group] for group in block.sequence]
        return AudioBlockOut(
            audio=sequence_audio(steps, tempo=block.tempo), caption=t(block.caption)
        )
    if isinstance(block, KeyboardBlock):
        return KeyboardBlockOut(
            low=block.low,
            high=block.high,
            highlight=block.highlight,
            labels=block.labels,
            caption=t(block.caption),
        )
    assert_never(block)
