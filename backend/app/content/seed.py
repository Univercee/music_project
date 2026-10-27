"""What a new installation starts with: the glossaries and the official courses.

They come from the `content/` directory of the release (`content/courses/*` for
every course after the first) and are stored only when the database does not have
them yet. After that the database is the source of
truth: the course is changed by its author in the editor, and a new release does
not touch it.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.auth.models import User
from app.content.address import course_address
from app.content.catalog_store import PRIVATE, PUBLIC, CourseRow, create_course, get_course
from app.content.repository import COURSE_PATH, Documents, MemoryDocuments, load_bundle
from app.content.store import (
    current_revision,
    glossary_documents,
    read_glossaries,
    write_glossaries,
)

logger = logging.getLogger(__name__)

# Arbitrary constant identifying the advisory lock that serialises seeding.
_SEED_LOCK = 0x464D4C_02


async def official_course_id(session: AsyncSession, owner_id: uuid.UUID) -> str | None:
    """The course the official account publishes: its first one."""
    return await session.scalar(
        select(CourseRow.id)
        .where(CourseRow.owner_id == owner_id)
        .order_by(CourseRow.created_at, CourseRow.id)
        .limit(1)
    )


def _visibility(documents: Documents, *, first: bool) -> str:
    """The official course is public once it has something to show learners. The other
    courses of a release start private: who sees a course is decided for the course as a
    whole, by its author in the studio, when its lessons are ready."""
    if not first:
        return PRIVATE
    bundle = load_bundle(MemoryDocuments(documents))
    shown = any(
        not lesson.retired and not bundle.topics[bundle.lesson_topic[slug]].retired
        for slug, lesson in bundle.lessons.items()
    )
    return PUBLIC if shown else PRIVATE


async def seed_content(
    session_factory: async_sessionmaker[AsyncSession],
    documents: Documents,
    owner_id: uuid.UUID,
    more_courses: Sequence[Documents] = (),
) -> str:
    """Store the glossaries and the official courses unless they are already there.

    `documents` is the first course, with the glossaries; `more_courses` follow it.
    Returns the id of the official course, the first one. Safe to call from every
    replica at start-up: an advisory lock lets one of them seed while the others
    wait and then find the work done.
    """
    async with session_factory() as session, session.begin():
        await session.execute(select(func.pg_advisory_xact_lock(_SEED_LOCK)))
        if await current_revision(session) is None or not await read_glossaries(session):
            await write_glossaries(session, glossary_documents(documents))
        elif await read_glossaries(session) != glossary_documents(documents):
            # Not replaced here: a term that is gone from the files may still be used
            # by somebody's lesson, and `content_sync glossary` checks that before it
            # writes. A start-up must not break what authors wrote.
            logger.warning(
                "the stored glossaries differ from this release's: run "
                "`python -m scripts.content_sync glossary` once every replica is updated"
            )
        existing = await official_course_id(session, owner_id)
        if existing is not None:
            return existing
        handle = await session.scalar(select(User.handle).where(User.id == owner_id))
        if handle is None:
            raise RuntimeError("the account that owns the seeded course does not exist")
        # The directory names its course; the address adds whose it is.
        first_id = course_address(handle, documents[COURSE_PATH]["id"])
        for course in (documents, *more_courses):
            seed_id = course_address(handle, course[COURSE_PATH]["id"])
            if await get_course(session, seed_id) is None:
                visibility = _visibility(course, first=seed_id == first_id)
                await create_course(
                    session, course, owner_id, course_id=seed_id, visibility=visibility
                )
        return first_id
