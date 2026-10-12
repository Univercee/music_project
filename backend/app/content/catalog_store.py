"""The catalog in PostgreSQL: courses, their topics, and lessons, one row each.

Everything authored has an owner. A course owns its topics and lessons; a lesson
may also stand alone, outside any course. The id of a row is its address
(`content.address`): `author/course`, `author/course/lesson`, `author/-/lesson`.
It names one thing in the whole installation, which is what lets progress and
attempts refer to a lesson or a topic without knowing the course, and it is made
by the application, never typed by an author.

In memory a course is the same set of documents as in the `content/` directory
("course.json", "topics/<id>/topic.json", ...), where topics and lessons go by the
last part of their address alone. This module converts between that form and the
rows, so the loader, the validator and the editor work on documents wherever they
came from, and nothing else knows the table layout.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    ForeignKey,
    String,
    Text,
    delete,
    select,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.content.address import ID_LENGTH, local, within
from app.content.repository import (
    COURSE_PATH,
    Documents,
    course_i18n_path,
    lesson_i18n_path,
    lesson_path,
    topic_i18n_path,
    topic_path,
)
from app.core.db import Base, utcnow

PRIVATE = "private"
PUBLIC = "public"
VISIBILITIES = (PRIVATE, PUBLIC)

# Moderation: `under_review` while a case about it is open, `blocked` once decided so.
OK = "ok"
UNDER_REVIEW = "under_review"
BLOCKED = "blocked"
MODERATION_STATES = (OK, UNDER_REVIEW, BLOCKED)

COURSE = "course"
LESSON = "lesson"

# Documents of a lesson that stands alone.
LESSON_DOCUMENT = "lesson.json"


def standalone_i18n_path(locale: str) -> str:
    return f"i18n/{locale}.json"


def _in(column: str, values: Iterable[str]) -> str:
    return "{} IN ({})".format(column, ", ".join(f"'{value}'" for value in values))


class CourseRow(Base):
    __tablename__ = "courses"
    __table_args__ = (
        CheckConstraint(_in("visibility", VISIBILITIES), name="known_visibility"),
        CheckConstraint(_in("moderation_state", MODERATION_STATES), name="known_moderation_state"),
    )

    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    # The author. Nobody else may edit the course.
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    # private: only the author and those given access; public: listed in the hub.
    visibility: Mapped[str] = mapped_column(String(16), default=PRIVATE)
    archived: Mapped[bool] = mapped_column(default=False)
    moderation_state: Mapped[str] = mapped_column(String(16), default=OK)
    # What the moderator wrote when blocking it, for the author to read.
    moderation_note: Mapped[str | None] = mapped_column(String(2000), default=None)
    # `json`, not `jsonb`: it keeps the key order authors wrote, so an export diffs cleanly.
    body: Mapped[dict[str, Any]] = mapped_column(JSON)
    # {locale: {key: text}}
    texts: Mapped[dict[str, Any]] = mapped_column(JSON)
    # What the hub shows without loading the course: see `course_summary`.
    summary: Mapped[dict[str, Any]] = mapped_column(default=dict)
    search_text: Mapped[str] = mapped_column(Text, default="")
    # Grows with every change to the course or to anything in it. A process that
    # holds a loaded copy compares this number to know whether the copy is current.
    version: Mapped[int] = mapped_column(BigInteger, default=1)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )


class TopicRow(Base):
    __tablename__ = "topics"

    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    course_id: Mapped[str] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    body: Mapped[dict[str, Any]] = mapped_column(JSON)
    texts: Mapped[dict[str, Any]] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)


class LessonRow(Base):
    __tablename__ = "lessons"
    __table_args__ = (
        CheckConstraint(_in("visibility", VISIBILITIES), name="known_visibility"),
        CheckConstraint(_in("moderation_state", MODERATION_STATES), name="known_moderation_state"),
        # In a course a lesson sits in one of its topics; alone it has neither.
        CheckConstraint("(course_id IS NULL) = (topic_id IS NULL)", name="in_a_topic_or_alone"),
    )

    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    course_id: Mapped[str | None] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), index=True, default=None
    )
    topic_id: Mapped[str | None] = mapped_column(
        ForeignKey("topics.id", ondelete="CASCADE"), default=None
    )
    # The next four describe a lesson that stands alone. Inside a course they are
    # the course's: its visibility, state and languages apply to all its lessons.
    visibility: Mapped[str] = mapped_column(String(16), default=PRIVATE)
    archived: Mapped[bool] = mapped_column(default=False)
    moderation_state: Mapped[str] = mapped_column(String(16), default=OK)
    moderation_note: Mapped[str | None] = mapped_column(String(2000), default=None)
    locales: Mapped[list[Any] | None] = mapped_column(default=None)
    default_locale: Mapped[str | None] = mapped_column(String(16), default=None)
    body: Mapped[dict[str, Any]] = mapped_column(JSON)
    texts: Mapped[dict[str, Any]] = mapped_column(JSON)
    summary: Mapped[dict[str, Any]] = mapped_column(default=dict)
    search_text: Mapped[str] = mapped_column(Text, default="")
    version: Mapped[int] = mapped_column(BigInteger, default=1)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )


# ------------------------------------------------------------------------- summaries


def _localized(texts: dict[str, Any], key: str | None) -> dict[str, str]:
    """The text behind a key in every language that has one."""
    if not key:
        return {}
    return {
        locale: bundle[key]
        for locale, bundle in texts.items()
        if isinstance(bundle.get(key), str) and bundle[key].strip()
    }


def _search_text(*groups: dict[str, str]) -> str:
    return " ".join(text.lower() for group in groups for text in group.values())


def lesson_summary(body: dict[str, Any], texts: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """What a list shows of a lesson, and the text a search runs over."""
    title = _localized(texts, body.get("title"))
    description = _localized(texts, body.get("description"))
    summary = {
        "title": title,
        "description": description,
        "estimatedMinutes": body.get("estimatedMinutes", 50),
        "stepCount": len(body.get("steps", [])),
    }
    return summary, _search_text(title, description)


def course_summary(
    body: dict[str, Any], texts: dict[str, Any], topic_count: int, lesson_count: int
) -> tuple[dict[str, Any], str]:
    title = _localized(texts, body.get("title"))
    summary = {
        "title": title,
        "locales": body.get("locales", []),
        "defaultLocale": body.get("defaultLocale"),
        "topicCount": topic_count,
        "lessonCount": lesson_count,
    }
    return summary, _search_text(title)


# ------------------------------------------------------------- rows <-> documents

_TOPIC = re.compile(r"^topics/([^/]+)/topic\.json$")
_TOPIC_I18N = re.compile(r"^topics/([^/]+)/i18n/([^/]+)\.json$")
_LESSON = re.compile(r"^topics/([^/]+)/lessons/([^/]+)/lesson\.json$")
_LESSON_I18N = re.compile(r"^topics/([^/]+)/lessons/([^/]+)/i18n/([^/]+)\.json$")
_COURSE_I18N = re.compile(r"^i18n/([^/]+)\.json$")


def course_documents(
    course: CourseRow, topics: Iterable[TopicRow], lessons: Iterable[LessonRow]
) -> Documents:
    """A course and everything in it, as the documents of a content directory."""
    documents: Documents = {COURSE_PATH: course.body}
    for locale, texts in course.texts.items():
        documents[course_i18n_path(locale)] = texts
    for topic in topics:
        slug = local(topic.id)
        documents[topic_path(slug)] = topic.body
        for locale, texts in topic.texts.items():
            documents[topic_i18n_path(slug, locale)] = texts
    for lesson in lessons:
        assert lesson.topic_id is not None
        topic_slug, slug = local(lesson.topic_id), local(lesson.id)
        documents[lesson_path(topic_slug, slug)] = lesson.body
        for locale, texts in lesson.texts.items():
            documents[lesson_i18n_path(topic_slug, slug, locale)] = texts
    return documents


def lesson_documents(lesson: LessonRow) -> Documents:
    """A lesson that stands alone, as documents."""
    documents: Documents = {LESSON_DOCUMENT: lesson.body}
    for locale, texts in lesson.texts.items():
        documents[standalone_i18n_path(locale)] = texts
    return documents


@dataclass(slots=True)
class _Part:
    """The documents of one row, gathered from their paths."""

    body: dict[str, Any] | None = None
    texts: dict[str, dict[str, str]] | None = None

    def text(self, locale: str, value: dict[str, str]) -> None:
        self.texts = {**(self.texts or {}), locale: value}


@dataclass(slots=True)
class _Split:
    course: _Part
    # By the names the documents use: the last part of each address.
    topics: dict[str, _Part]
    # lesson -> (topic, documents)
    lessons: dict[str, tuple[str, _Part]]


def split_documents(documents: Documents) -> _Split:
    """Sort course documents by the row each belongs to. Other paths (the glossaries,
    which are not part of a course) are ignored."""
    split = _Split(course=_Part(), topics={}, lessons={})
    for path, body in documents.items():
        if path == COURSE_PATH:
            split.course.body = body
        elif match := _COURSE_I18N.match(path):
            split.course.text(match[1], body)
        elif match := _TOPIC.match(path):
            split.topics.setdefault(match[1], _Part()).body = body
        elif match := _TOPIC_I18N.match(path):
            split.topics.setdefault(match[1], _Part()).text(match[2], body)
        elif match := _LESSON.match(path):
            split.lessons.setdefault(match[2], (match[1], _Part()))[1].body = body
        elif match := _LESSON_I18N.match(path):
            split.lessons.setdefault(match[2], (match[1], _Part()))[1].text(match[3], body)
    return split


# ---------------------------------------------------------------------------- reading


async def get_course(
    session: AsyncSession, course_id: str, *, lock: bool = False
) -> CourseRow | None:
    """A course row. With `lock`, held for the rest of the transaction: two saves to
    one course, on any replicas, then run one after the other."""
    statement = select(CourseRow).where(CourseRow.id == course_id)
    if lock:
        statement = statement.with_for_update()
    course: CourseRow | None = await session.scalar(statement)
    return course


async def read_course_documents(session: AsyncSession, course: CourseRow) -> Documents:
    topics = await session.scalars(select(TopicRow).where(TopicRow.course_id == course.id))
    lessons = await session.scalars(select(LessonRow).where(LessonRow.course_id == course.id))
    return course_documents(course, topics, lessons)


# ---------------------------------------------------------------------------- writing


async def write_course_documents(
    session: AsyncSession, course: CourseRow, changes: Documents, user_id: uuid.UUID | None
) -> None:
    """Store changed documents of a course in their rows and bump its version.

    New topics and lessons get rows of their own; nothing is deleted. The caller
    holds the course row locked and commits.

    A topic and a lesson are found by their address under this course, so nothing
    written here can touch a row of another course.
    """
    now = utcnow()
    split = split_documents(changes)
    if split.course.body is not None:
        course.body = split.course.body
    if split.course.texts is not None:
        course.texts = {**course.texts, **split.course.texts}

    for topic_slug, part in split.topics.items():
        topic_id = within(course.id, topic_slug)
        topic = await session.get(TopicRow, topic_id)
        if topic is None:
            topic = TopicRow(id=topic_id, course_id=course.id, body={}, texts={})
            session.add(topic)
        if part.body is not None:
            topic.body = part.body
        if part.texts is not None:
            topic.texts = {**topic.texts, **part.texts}
        topic.updated_at = now

    for lesson_slug, (topic_slug, part) in split.lessons.items():
        lesson_id = within(course.id, lesson_slug)
        lesson = await session.get(LessonRow, lesson_id)
        if lesson is None:
            lesson = LessonRow(
                id=lesson_id,
                owner_id=course.owner_id,
                course_id=course.id,
                topic_id=within(course.id, topic_slug),
                body={},
                texts={},
            )
            session.add(lesson)
        if part.body is not None:
            lesson.body = part.body
        if part.texts is not None:
            lesson.texts = {**lesson.texts, **part.texts}
        lesson.summary, lesson.search_text = lesson_summary(lesson.body, lesson.texts)
        lesson.updated_at = now
        lesson.updated_by = user_id

    await session.flush()
    await _refresh_course(session, course, user_id, now)


async def _refresh_course(
    session: AsyncSession, course: CourseRow, user_id: uuid.UUID | None, now: datetime
) -> None:
    """Recompute what is derived from the course's content and mark it changed."""
    topic_ids = list(course.body.get("topics", []))
    topics = {
        local(row.id): row
        for row in await session.scalars(select(TopicRow).where(TopicRow.course_id == course.id))
    }
    # Hidden topics and lessons are not what the hub advertises.
    shown = [
        topics[key] for key in topic_ids if key in topics and not topics[key].body.get("retired")
    ]
    retired = {
        local(key)
        for key in await session.scalars(
            select(LessonRow.id).where(
                LessonRow.course_id == course.id, LessonRow.body["retired"].as_boolean().is_(True)
            )
        )
    }
    lesson_count = sum(
        1 for topic in shown for lesson in topic.body.get("lessons", []) if lesson not in retired
    )
    course.summary, course.search_text = course_summary(
        course.body, course.texts, len(shown), lesson_count
    )
    course.version = (course.version or 0) + 1
    course.updated_at = now
    course.updated_by = user_id


async def create_course(
    session: AsyncSession,
    documents: Documents,
    owner_id: uuid.UUID,
    *,
    course_id: str,
    visibility: str = PRIVATE,
) -> CourseRow:
    """Store a whole course from its documents, at this address. The caller commits."""
    body = documents[COURSE_PATH]
    course = CourseRow(
        id=course_id, owner_id=owner_id, visibility=visibility, body=body, texts={}, version=0
    )
    session.add(course)
    await session.flush()
    await write_course_documents(session, course, documents, owner_id)
    return course


async def replace_course(
    session: AsyncSession, course: CourseRow, documents: Documents, user_id: uuid.UUID | None
) -> None:
    """Make the stored course exactly `documents`: rows the documents no longer
    mention are removed. The caller holds the course locked and commits."""
    split = split_documents(documents)
    kept_lessons = [within(course.id, slug) for slug in split.lessons]
    kept_topics = [within(course.id, slug) for slug in split.topics]
    await session.execute(
        delete(LessonRow).where(LessonRow.course_id == course.id, LessonRow.id.notin_(kept_lessons))
    )
    await session.execute(
        delete(TopicRow).where(TopicRow.course_id == course.id, TopicRow.id.notin_(kept_topics))
    )
    course.texts = {}
    for topic in await session.scalars(select(TopicRow).where(TopicRow.course_id == course.id)):
        topic.texts = {}
    for lesson in await session.scalars(select(LessonRow).where(LessonRow.course_id == course.id)):
        lesson.texts = {}
    await write_course_documents(session, course, documents, user_id)
