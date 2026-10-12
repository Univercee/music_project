"""Finding and loading content for a request.

A request names a course, a lesson or a topic by its address, which is its id (see
`content.address`). The reader finds the root it
belongs to (the course, or the lesson itself when it stands alone), which is what
access is decided for, and hands out the loaded content, from this process's cache
when the stored version has not changed.

It does not decide access itself: it returns the root, and the caller asks
`content.access` with the account that is asking.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Sequence
from dataclasses import replace
from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import ViewerId
from app.auth.models import User
from app.content.access import Root
from app.content.catalog_store import (
    COURSE,
    LESSON,
    PRIVATE,
    CourseRow,
    LessonRow,
    TopicRow,
    lesson_documents,
    read_course_documents,
)
from app.content.grants import has_grant
from app.content.provider import ContentCache, Glossaries, GlossaryProvider
from app.content.repository import ContentError, MemoryDocuments, load_bundle
from app.content.service import CourseContent, LessonContent, Scope, load_lesson
from app.core.db import SessionDep
from app.core.errors import NotFoundError

_ROOT_COLUMNS = ("id", "owner_id", "visibility", "archived", "moderation_state", "version")


def _not_found(kind: str, key: str) -> NotFoundError:
    # Worded exactly like the refusal of something that exists but may not be seen
    # (core.authz.authorize with `hidden`), so the two cannot be told apart.
    del key
    return NotFoundError("not found", code=f"{kind}_not_found")


class ContentReader:
    def __init__(
        self,
        session: AsyncSession,
        cache: ContentCache,
        glossaries: GlossaryProvider,
        viewer_id: uuid.UUID | None = None,
    ) -> None:
        self._session = session
        self._cache = cache
        self._glossaries = glossaries
        # The account asking: what was shared with it counts when a root is described.
        self._viewer_id = viewer_id

    async def glossaries(self) -> Glossaries:
        return await self._glossaries.get()

    # ------------------------------------------------------------------------ roots

    async def course_root(self, course_id: str) -> Root:
        row = (
            await self._session.execute(
                select(*(getattr(CourseRow, name) for name in _ROOT_COLUMNS)).where(
                    CourseRow.id == course_id
                )
            )
        ).one_or_none()
        if row is None:
            raise _not_found(COURSE, course_id)
        return await self._root(COURSE, row)

    async def lesson_root(self, lesson_id: str) -> Root:
        """The root a lesson belongs to: its course, or the lesson itself."""
        row = (
            await self._session.execute(
                select(
                    LessonRow.course_id, *(getattr(LessonRow, name) for name in _ROOT_COLUMNS)
                ).where(LessonRow.id == lesson_id)
            )
        ).one_or_none()
        if row is None:
            raise _not_found(LESSON, lesson_id)
        course_id, *own = row
        if course_id is not None:
            return await self.course_root(course_id)
        return await self._root(LESSON, own)

    async def _root(self, kind: str, columns: Sequence[Any]) -> Root:
        root = Root(kind, *columns)
        viewer = self._viewer_id
        # Only private content of someone else can be something that was shared.
        if viewer is None or viewer == root.owner_id or root.visibility != PRIVATE:
            return root
        granted = await has_grant(self._session, kind, root.id, root.owner_id, viewer)
        return replace(root, granted=True) if granted else root

    async def topic_root(self, topic_id: str) -> Root:
        course_id = await self._session.scalar(
            select(TopicRow.course_id).where(TopicRow.id == topic_id)
        )
        if course_id is None:
            raise _not_found("topic", topic_id)
        return await self.course_root(course_id)

    # ---------------------------------------------------------------------- content

    async def load(self, root: Root) -> Scope:
        """The content of a root, as it is stored right now."""
        if root.kind == COURSE:
            return await self.course(root)
        return await self.standalone_lesson(root)

    async def course(self, root: Root) -> CourseContent:
        glossaries = await self.glossaries()
        version = (root.version, glossaries.revision)
        cached = self._cache.get(COURSE, root.id, version)
        if isinstance(cached, CourseContent):
            return cached
        row = await self._session.get(CourseRow, root.id)
        if row is None:
            raise _not_found(COURSE, root.id)
        documents = {**await read_course_documents(self._session, row), **glossaries.documents}
        # Parsing and validating is CPU work; keep it off the event loop.
        bundle = await asyncio.to_thread(load_bundle, MemoryDocuments(documents))
        content = CourseContent(bundle, row.id)
        # The row may have moved on since `root` was read; store under what was loaded.
        self._cache.put(COURSE, root.id, (row.version, glossaries.revision), content)
        return content

    async def standalone_lesson(self, root: Root) -> LessonContent:
        glossaries = await self.glossaries()
        version = (root.version, glossaries.revision)
        cached = self._cache.get(LESSON, root.id, version)
        if isinstance(cached, LessonContent):
            return cached
        row = await self._session.get(LessonRow, root.id)
        if row is None or row.course_id is not None:
            raise _not_found(LESSON, root.id)
        content = await asyncio.to_thread(
            load_lesson,
            lesson_documents(row),
            lesson_id=row.id,
            locales=tuple(row.locales or ()),
            default_locale=row.default_locale or "",
            glossaries=glossaries.by_locale,
            glossary_documents=glossaries.documents,
        )
        self._cache.put(LESSON, root.id, (row.version, glossaries.revision), content)
        return content

    async def owner(self, owner_id: uuid.UUID) -> tuple[str, str]:
        """The author of a root as shown beside it: the name and the handle."""
        row = (
            await self._session.execute(
                select(User.display_name, User.handle).where(User.id == owner_id)
            )
        ).one_or_none()
        return (row[0], row[1] or "") if row else ("", "")


def get_reader(request: Request, session: SessionDep, viewer_id: ViewerId) -> ContentReader:
    return ContentReader(
        session, request.app.state.content_cache, request.app.state.glossaries, viewer_id
    )


ReaderDep = Annotated[ContentReader, Depends(get_reader)]

__all__ = ["ContentError", "ContentReader", "ReaderDep", "get_reader"]
