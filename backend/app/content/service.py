"""Read access to loaded content, and its localized projection for the API."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Protocol, assert_never

from fastapi import Depends, Request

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
)
from app.content.repository import ContentBundle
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


class ContentService:
    """Read access to one loaded, immutable version of the course."""

    def __init__(self, bundle: ContentBundle) -> None:
        self._bundle = bundle
        self.version = bundle.version
        self.locales = tuple(bundle.course.locales)
        self.default_locale = bundle.course.default_locale

    @property
    def bundle(self) -> ContentBundle:
        return self._bundle

    # ------------------------------------------------------------------ localization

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
        bundle = self._bundle.messages.get(bundle_id, {})
        primary = bundle.get(locale, {})
        fallback = bundle.get(self.default_locale, {})

        def translate(key: str | None) -> str | None:
            if key is None:
                return None
            return primary.get(key) or fallback.get(key) or (key if keep_missing else None)

        return translate

    def glossary(self, locale: str) -> Glossary:
        return self._bundle.glossaries[locale]

    # ---------------------------------------------------------------------- raw access

    def lesson(self, lesson_id: str) -> Lesson:
        try:
            return self._bundle.lessons[lesson_id]
        except KeyError:
            raise NotFoundError(f"unknown lesson: {lesson_id}", code="lesson_not_found") from None

    def topic(self, topic_id: str) -> Topic:
        try:
            return self._bundle.topics[topic_id]
        except KeyError:
            raise NotFoundError(f"unknown topic: {topic_id}", code="topic_not_found") from None

    def topic_of(self, lesson_id: str) -> str:
        self.lesson(lesson_id)
        return self._bundle.lesson_topic[lesson_id]

    def structure(self, *, include_retired: bool = False) -> CourseStructure:
        """Topics and lessons in order. Retired ones are what learners no longer see."""
        topics = tuple(
            TopicStructure(
                id=topic_id,
                lessons=tuple(
                    lesson_id
                    for lesson_id in topic.lessons
                    if include_retired or not self._bundle.lessons[lesson_id].retired
                ),
            )
            for topic_id, topic in self._bundle.topics.items()
            if include_retired or not topic.retired
        )
        return CourseStructure(unlock=self._bundle.course.unlock, topics=topics)

    # ------------------------------------------------------------------- projections

    def course_out(self, locale: str) -> CourseOut:
        course = self._bundle.course
        topics: list[TopicOut] = []
        for structure in self.structure().topics:
            topic = self._bundle.topics[structure.id]
            t = self.translator(f"topic:{topic.id}", locale)
            topics.append(
                TopicOut(
                    id=topic.id,
                    title=t(topic.title) or topic.id,
                    description=t(topic.description),
                    lessons=[
                        self._lesson_summary(lesson_id, locale) for lesson_id in structure.lessons
                    ],
                    check=_assessment_info(topic.check),
                )
            )
        return CourseOut(
            id=course.id,
            title=self.translator("course", locale)(course.title) or course.id,
            content_version=self.version,
            locale=locale,
            locales=list(self.locales),
            unlock=course.unlock,
            topics=topics,
        )

    def lesson_out(self, lesson_id: str, locale: str) -> LessonOut:
        lesson = self.lesson(lesson_id)
        t = self.translator(f"lesson:{lesson_id}", locale)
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
            id=lesson.id,
            topic_id=self._bundle.lesson_topic[lesson_id],
            title=t(lesson.title) or lesson.id,
            description=t(lesson.description),
            estimated_minutes=lesson.estimated_minutes,
            steps=steps,
            test=_assessment_info(lesson.test),
        )

    def _lesson_summary(self, lesson_id: str, locale: str) -> LessonSummary:
        lesson = self._bundle.lessons[lesson_id]
        t = self.translator(f"lesson:{lesson_id}", locale)
        return LessonSummary(
            id=lesson.id,
            title=t(lesson.title) or lesson.id,
            description=t(lesson.description),
            estimated_minutes=lesson.estimated_minutes,
            step_count=len(lesson.steps),
        )


def _assessment_info(assessment: Assessment) -> AssessmentInfo:
    return AssessmentInfo(item_count=assessment.item_count(), pass_score=assessment.pass_score)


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


class _Provider(Protocol):
    async def get(self, *, fresh: bool = False) -> ContentService: ...


async def get_content(request: Request) -> ContentService:
    """The current content. The provider reloads it when another replica has changed it.

    It looks for such a change every now and then, not on every request. A request
    that says `Cache-Control: no-cache` makes it look now: the loaded copy is a cache,
    and this is how HTTP asks one to check with its origin. The app sends it for
    admins, who must see what they have just saved whichever replica answers.
    """
    provider: _Provider = request.app.state.content
    fresh = "no-cache" in request.headers.get("cache-control", "").lower()
    return await provider.get(fresh=fresh)


ContentDep = Annotated[ContentService, Depends(get_content)]
