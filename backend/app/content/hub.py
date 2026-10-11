"""The hub: everything that is published for everyone.

A public course is one entry, however many lessons it has; its lessons are reached
through it. A public lesson that stands alone is an entry of its own. Archived and
blocked items are not listed, and neither is anything private.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import OFFICIAL_USER_ID, User
from app.content.catalog_store import (
    BLOCKED,
    COURSE,
    LESSON,
    PRIVATE,
    PUBLIC,
    CourseRow,
    LessonRow,
)
from app.content.grants import AccessGrant
from app.content.schemas import AuthorOut, CatalogItemOut, CatalogPageOut

MAX_PAGE = 50


def pick(texts: dict[str, str] | None, locale: str, default_locale: str | None) -> str | None:
    """A text in the asked language, else in the item's own main language, else any."""
    if not texts:
        return None
    return texts.get(locale) or texts.get(default_locale or "") or next(iter(texts.values()), None)


def _listed(model: type[CourseRow] | type[LessonRow], query: str | None) -> list[Any]:
    conditions: list[Any] = [
        model.visibility == PUBLIC,
        model.archived.is_(False),
        model.moderation_state != BLOCKED,
    ]
    if query:
        conditions.append(model.search_text.contains(query.lower(), autoescape=True))
    return conditions


async def list_catalog(
    session: AsyncSession, *, locale: str, query: str | None, offset: int, limit: int
) -> CatalogPageOut:
    """A page of the hub, most recently changed first."""
    limit = min(limit, MAX_PAGE)
    reach = offset + limit + 1
    courses = await session.execute(
        select(
            CourseRow.id,
            CourseRow.owner_id,
            CourseRow.summary,
            CourseRow.updated_at,
            User.display_name,
        )
        .join(User, User.id == CourseRow.owner_id)
        .where(*_listed(CourseRow, query))
        .order_by(CourseRow.updated_at.desc(), CourseRow.id)
        .limit(reach)
    )
    lessons = await session.execute(
        select(
            LessonRow.id,
            LessonRow.owner_id,
            LessonRow.summary,
            LessonRow.updated_at,
            User.display_name,
            LessonRow.locales,
            LessonRow.default_locale,
        )
        .join(User, User.id == LessonRow.owner_id)
        .where(LessonRow.course_id.is_(None), *_listed(LessonRow, query))
        .order_by(LessonRow.updated_at.desc(), LessonRow.id)
        .limit(reach)
    )

    items = [_course_item(row, locale) for row in courses]
    items += [_lesson_item(row, locale) for row in lessons]
    # The official course leads; the rest follow, most recently changed first.
    items.sort(key=lambda item: (not item.author.official, -item.updated_at.timestamp(), item.id))
    page = items[offset : offset + limit]
    more = len(items) > offset + limit
    return CatalogPageOut(items=page, next_cursor=str(offset + limit) if more else None)


_COURSE_COLUMNS = (
    CourseRow.id,
    CourseRow.owner_id,
    CourseRow.summary,
    CourseRow.updated_at,
    User.display_name,
)
_LESSON_COLUMNS = (
    LessonRow.id,
    LessonRow.owner_id,
    LessonRow.summary,
    LessonRow.updated_at,
    User.display_name,
    LessonRow.locales,
    LessonRow.default_locale,
)


def _author(owner_id: Any, name: str) -> AuthorOut:
    return AuthorOut(id=owner_id, name=name, official=owner_id == OFFICIAL_USER_ID)


def _course_item(row: Any, locale: str) -> CatalogItemOut:
    key, owner_id, summary, updated_at, name = row
    return CatalogItemOut(
        kind=COURSE,
        id=key,
        title=pick(summary.get("title"), locale, summary.get("defaultLocale")) or key,
        description=None,
        author=_author(owner_id, name),
        locales=list(summary.get("locales", [])),
        topic_count=summary.get("topicCount", 0),
        lesson_count=summary.get("lessonCount", 0),
        updated_at=updated_at,
    )


def _lesson_item(row: Any, locale: str) -> CatalogItemOut:
    key, owner_id, summary, updated_at, name, locales, default_locale = row
    return CatalogItemOut(
        kind=LESSON,
        id=key,
        title=pick(summary.get("title"), locale, default_locale) or key,
        description=pick(summary.get("description"), locale, default_locale),
        author=_author(owner_id, name),
        locales=list(locales or []),
        estimated_minutes=summary.get("estimatedMinutes"),
        updated_at=updated_at,
    )


async def list_shared(
    session: AsyncSession, *, viewer_id: Any, locale: str
) -> list[CatalogItemOut]:
    """Private courses and lessons their authors gave this account access to.

    They are in nobody's hub, so this list is how the account finds them. What an
    author has archived or a moderator has blocked is left out: it cannot be opened.
    """

    def open_to_grantee(model: type[CourseRow] | type[LessonRow]) -> list[Any]:
        return [
            model.visibility == PRIVATE,
            model.archived.is_(False),
            model.moderation_state != BLOCKED,
            AccessGrant.student_id == viewer_id,
        ]

    courses = await session.execute(
        select(*_COURSE_COLUMNS)
        .join(User, User.id == CourseRow.owner_id)
        .join(AccessGrant, AccessGrant.course_id == CourseRow.id)
        .where(*open_to_grantee(CourseRow))
    )
    lessons = await session.execute(
        select(*_LESSON_COLUMNS)
        .join(User, User.id == LessonRow.owner_id)
        .join(AccessGrant, AccessGrant.lesson_id == LessonRow.id)
        .where(LessonRow.course_id.is_(None), *open_to_grantee(LessonRow))
    )
    items = [_course_item(row, locale) for row in courses]
    items += [_lesson_item(row, locale) for row in lessons]
    items.sort(key=lambda item: (-item.updated_at.timestamp(), item.id))
    return items
