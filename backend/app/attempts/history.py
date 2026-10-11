"""Finished attempts as a list: the history of what a learner has taken.

Every run of a lesson test or a topic check is kept, however many times it is
repeated. Practice is not listed: it is not graded as a whole.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attempts.models import FINISHED, Attempt
from app.attempts.schemas import AttemptSummaryOut, HistoryPageOut
from app.content.catalog_store import CourseRow, LessonRow, TopicRow
from app.content.hub import pick

GRADED_KINDS = ("lesson_test", "topic_check")
MAX_PAGE = 50


async def titles_of(
    session: AsyncSession, attempts: Sequence[Attempt], locale: str
) -> dict[uuid.UUID, str]:
    """What each attempt was a test of, in words: the title of the lesson or topic.

    Taken from the content as it is now. If it is gone, the id stands in.
    """
    lesson_ids = {a.target_id for a in attempts if a.kind == "lesson_test"}
    topic_ids = {a.target_id for a in attempts if a.kind == "topic_check"}
    lessons: dict[str, tuple[dict[str, Any], str | None, str | None]] = {}
    if lesson_ids:
        rows = await session.execute(
            select(
                LessonRow.id, LessonRow.summary, LessonRow.default_locale, LessonRow.course_id
            ).where(LessonRow.id.in_(lesson_ids))
        )
        lessons = {key: (summary, default, course) for key, summary, default, course in rows}
    topics: dict[str, tuple[dict[str, Any], dict[str, Any], str]] = {}
    if topic_ids:
        rows = await session.execute(
            select(TopicRow.id, TopicRow.body, TopicRow.texts, TopicRow.course_id).where(
                TopicRow.id.in_(topic_ids)
            )
        )
        topics = {key: (body, texts, course) for key, body, texts, course in rows}
    course_ids = {course for _, _, course in lessons.values() if course} | {
        course for _, _, course in topics.values()
    }
    defaults: dict[str, str | None] = {}
    if course_ids:
        rows = await session.execute(
            select(CourseRow.id, CourseRow.summary).where(CourseRow.id.in_(course_ids))
        )
        defaults = {key: summary.get("defaultLocale") for key, summary in rows}

    titles: dict[uuid.UUID, str] = {}
    for attempt in attempts:
        title: str | None = None
        if attempt.kind == "lesson_test" and attempt.target_id in lessons:
            summary, default, course = lessons[attempt.target_id]
            title = pick(summary.get("title"), locale, default or defaults.get(course or ""))
        elif attempt.kind == "topic_check" and attempt.target_id in topics:
            body, texts, course = topics[attempt.target_id]
            key = body.get("title")
            by_locale = {
                code: bundle[key]
                for code, bundle in texts.items()
                if isinstance(bundle.get(key), str) and bundle[key].strip()
            }
            title = pick(by_locale, locale, defaults.get(course))
        titles[attempt.id] = title or attempt.target_id
    return titles


def summary_of(attempt: Attempt, title: str) -> AttemptSummaryOut:
    return AttemptSummaryOut(
        id=attempt.id,
        kind=attempt.kind,
        target_id=attempt.target_id,
        title=title,
        root_kind=attempt.root_kind,
        root_id=attempt.root_id,
        score=attempt.score or 0.0,
        passed=bool(attempt.passed),
        pass_score=attempt.pass_score,
        item_count=len(attempt.items),
        started_at=attempt.started_at,
        finished_at=attempt.finished_at or attempt.started_at,
    )


async def history(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    locale: str,
    kind: str | None,
    target_id: str | None,
    offset: int,
    limit: int,
) -> HistoryPageOut:
    """A learner's finished tests and checks, the latest first."""
    limit = min(limit, MAX_PAGE)
    statement = (
        select(Attempt)
        .where(
            Attempt.user_id == user_id,
            Attempt.status == FINISHED,
            Attempt.kind.in_([kind] if kind in GRADED_KINDS else GRADED_KINDS),
        )
        .order_by(Attempt.finished_at.desc(), Attempt.id)
    )
    if target_id:
        statement = statement.where(Attempt.target_id == target_id)
    rows = list(await session.scalars(statement.offset(offset).limit(limit + 1)))
    more = len(rows) > limit
    rows = rows[:limit]
    titles = await titles_of(session, rows, locale)
    return HistoryPageOut(
        items=[summary_of(attempt, titles[attempt.id]) for attempt in rows],
        next_cursor=str(offset + limit) if more else None,
    )
