"""What an author owns: the list of it, creating courses, standalone lessons, and
who gets to see each thing.

Editing the inside of a course is `service.ContentEditor`. This module covers what
is around it: everything a course and a standalone lesson have in common.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.authoring.checks import checked
from app.authoring.drafts import DraftError, from_draft, text_of, to_draft
from app.authoring.schemas import (
    ContentInvalid,
    CreatedOut,
    NewCourseIn,
    NewStandaloneLessonIn,
    ProblemOut,
    PublicationIn,
    PublicationOut,
    SaveOut,
    SaveStandaloneLessonIn,
    StandaloneLessonOut,
    StudioItemOut,
    StudioOut,
)
from app.authoring.service import revision_of
from app.content.address import NO_COURSE, course_address, local, standalone_address
from app.content.catalog_store import (
    BLOCKED,
    COURSE,
    LESSON,
    LESSON_DOCUMENT,
    PRIVATE,
    CourseRow,
    LessonRow,
    create_course,
    get_course,
    lesson_documents,
    lesson_summary,
    standalone_i18n_path,
)
from app.content.provider import Glossaries
from app.content.reader import ContentReader
from app.content.repository import (
    COURSE_PATH,
    ContentError,
    Documents,
    MemoryDocuments,
    course_i18n_path,
    load_bundle,
)
from app.content.service import LessonContent, load_lesson
from app.content.validation import Problem, find_lesson_problems, find_problems
from app.core.config import Settings
from app.core.db import utcnow
from app.core.errors import ConflictError, NotFoundError
from app.core.slugs import slugify, unique_slug


def publication_of(row: CourseRow | LessonRow) -> PublicationOut:
    return PublicationOut(
        visibility=row.visibility,
        archived=row.archived,
        moderation_state=row.moderation_state,
        moderation_note=row.moderation_note if row.moderation_state == BLOCKED else None,
    )


def _invalid(where: str, message: str) -> ContentInvalid:
    return ContentInvalid([Problem(where, message)])


def _from_content_error(exc: ContentError) -> ContentInvalid:
    return ContentInvalid([Problem(*fault.partition(": ")[::2]) for fault in exc.problems])


def _languages(
    locales: Sequence[str], default_locale: str, glossaries: Glossaries, where: str
) -> None:
    """Content can be written in the languages the installation has a glossary for."""
    if len(set(locales)) != len(locales):
        raise _invalid(where, "a language is listed twice")
    unknown = [locale for locale in locales if locale not in glossaries.by_locale]
    if unknown:
        raise _invalid(where, f"no glossary for {', '.join(unknown)}")
    if default_locale not in locales:
        raise _invalid(where, "the default language must be one of the languages")


class Studio:
    def __init__(self, session: AsyncSession, reader: ContentReader, settings: Settings) -> None:
        self._session = session
        self._reader = reader
        self._settings = settings

    # ------------------------------------------------------------------- the list

    async def items(self, owner_id: uuid.UUID) -> StudioOut:
        """Everything this author has made, most recently changed first."""
        courses = await self._session.scalars(
            select(CourseRow)
            .where(CourseRow.owner_id == owner_id)
            .order_by(CourseRow.updated_at.desc(), CourseRow.id)
        )
        lessons = await self._session.scalars(
            select(LessonRow)
            .where(LessonRow.owner_id == owner_id, LessonRow.course_id.is_(None))
            .order_by(LessonRow.updated_at.desc(), LessonRow.id)
        )
        glossaries = await self._reader.glossaries()
        return StudioOut(
            courses=[
                StudioItemOut(
                    kind=COURSE,
                    id=row.id,
                    title=row.summary.get("title", {}),
                    locales=row.summary.get("locales", []),
                    default_locale=row.summary.get("defaultLocale"),
                    publication=publication_of(row),
                    topic_count=row.summary.get("topicCount", 0),
                    lesson_count=row.summary.get("lessonCount", 0),
                    updated_at=row.updated_at,
                )
                for row in courses
            ],
            lessons=[
                StudioItemOut(
                    kind=LESSON,
                    id=row.id,
                    title=row.summary.get("title", {}),
                    locales=list(row.locales or []),
                    default_locale=row.default_locale,
                    publication=publication_of(row),
                    updated_at=row.updated_at,
                )
                for row in lessons
            ],
            languages=list(glossaries.locales),
            max_courses=self._settings.authoring_max_courses,
            max_lessons=self._settings.authoring_max_lessons,
        )

    # --------------------------------------------------------------------- limits

    async def _require_room(
        self, owner_id: uuid.UUID, model: type[CourseRow] | type[LessonRow]
    ) -> None:
        owned = await self._session.scalar(
            select(func.count()).select_from(model).where(model.owner_id == owner_id)
        )
        limit = (
            self._settings.authoring_max_courses
            if model is CourseRow
            else self._settings.authoring_max_lessons
        )
        if (owned or 0) >= limit:
            kind = "courses" if model is CourseRow else "lessons"
            raise ConflictError(
                f"an author can have at most {limit} {kind}",
                code="limit_reached",
                details={"limit": limit},
            )

    async def require_room_for_lesson(self, owner_id: uuid.UUID) -> None:
        await self._require_room(owner_id, LessonRow)

    # -------------------------------------------------------------------- courses

    async def _handle(self, owner_id: uuid.UUID) -> str:
        handle = await self._session.scalar(select(User.handle).where(User.id == owner_id))
        if handle is None:
            raise NotFoundError("not found", code="user_not_found")
        return handle

    async def create_course(self, owner_id: uuid.UUID, data: NewCourseIn) -> CreatedOut:
        """Start a course: private, empty, in the given languages. Its address is made
        from the author's handle and its title."""
        await self._require_room(owner_id, CourseRow)
        glossaries = await self._reader.glossaries()
        _languages(data.locales, data.default_locale, glossaries, "course")
        titles = {
            locale: data.title[locale].strip()
            for locale in data.locales
            if data.title.get(locale, "").strip()
        }
        handle = await self._handle(owner_id)
        taken = {
            local(key)
            for key in await self._session.scalars(
                select(CourseRow.id).where(CourseRow.owner_id == owner_id)
            )
        }
        # "-" stands for "no course" in the address of a lesson; a slug is never that.
        name = titles.get(data.default_locale) or next(iter(titles.values()), "")
        slug = unique_slug(slugify(name, fallback="course"), taken | {NO_COURSE})
        course_id = course_address(handle, slug)
        documents: Documents = {
            COURSE_PATH: {
                "id": slug,
                "title": "title",
                "locales": data.locales,
                "defaultLocale": data.default_locale,
                "unlock": "sequential",
                "topics": [],
            },
            **{
                course_i18n_path(locale): ({"title": titles[locale]} if locale in titles else {})
                for locale in data.locales
            },
        }
        try:
            bundle = load_bundle(MemoryDocuments({**documents, **glossaries.documents}))
        except ContentError as exc:
            raise _from_content_error(exc) from exc
        problems = find_problems(bundle, owners={"course"}, lenient_translations=True)
        if any(problem.severity == "error" for problem in problems):
            raise ContentInvalid(problems)
        try:
            await create_course(
                self._session, documents, owner_id, course_id=course_id, visibility=PRIVATE
            )
            await self._session.commit()
        except IntegrityError:
            # The author made a course of the same name in another window just now.
            await self._session.rollback()
            raise ConflictError(
                "a course of this name was created a moment ago; try again", code="try_again"
            ) from None
        return CreatedOut(id=course_id)

    # ---------------------------------------------------------------- publication

    async def publish_course(self, course_id: str, data: PublicationIn) -> PublicationOut:
        course = await get_course(self._session, course_id, lock=True)
        if course is None:
            raise NotFoundError("not found", code="course_not_found")
        return await self._publish(course, data)

    async def publish_lesson(self, lesson_id: str, data: PublicationIn) -> PublicationOut:
        lesson = await self._standalone(lesson_id, lock=True)
        if lesson is None:
            raise NotFoundError("not found", code="lesson_not_found")
        return await self._publish(lesson, data)

    async def _publish(self, row: CourseRow | LessonRow, data: PublicationIn) -> PublicationOut:
        if data.visibility is not None:
            row.visibility = data.visibility
        if data.archived is not None:
            row.archived = data.archived
        row.updated_at = utcnow()
        await self._session.commit()
        return publication_of(row)

    # --------------------------------------------------------- standalone lessons

    async def _standalone(self, lesson_id: str, *, lock: bool = False) -> LessonRow | None:
        statement = select(LessonRow).where(
            LessonRow.id == lesson_id, LessonRow.course_id.is_(None)
        )
        if lock:
            statement = statement.with_for_update()
        lesson: LessonRow | None = await self._session.scalar(statement)
        return lesson

    async def lesson_draft(self, lesson_id: str) -> StandaloneLessonOut:
        row = await self._standalone(lesson_id)
        if row is None:
            raise NotFoundError("not found", code="lesson_not_found")
        glossaries = await self._reader.glossaries()
        locales = list(row.locales or [])
        content = await asyncio.to_thread(self._load, lesson_documents(row), row, glossaries)
        return StandaloneLessonOut(
            id=row.id,
            revision=revision_of(lesson_documents(row), _lesson_paths(locales)),
            locales=locales,
            default_locale=row.default_locale or "",
            publication=publication_of(row),
            lesson=to_draft(row.body, content.lesson(row.id), content.texts, locales),
        )

    @staticmethod
    def _load(documents: Documents, row: LessonRow, glossaries: Glossaries) -> LessonContent:
        return load_lesson(
            documents,
            lesson_id=row.id,
            locales=tuple(row.locales or ()),
            default_locale=row.default_locale or "",
            glossaries=glossaries.by_locale,
            glossary_documents=glossaries.documents,
        )

    async def create_lesson(
        self, payload: NewStandaloneLessonIn, owner_id: uuid.UUID, *, dry_run: bool
    ) -> SaveOut:
        """Start a lesson outside any course: private, in the given languages. Its
        address is made from the author's handle and its title."""
        glossaries = await self._reader.glossaries()
        await self._require_room(owner_id, LessonRow)
        locales = list(payload.locales)
        _languages(locales, payload.default_locale, glossaries, "lesson")
        handle = await self._handle(owner_id)
        taken = {
            local(key)
            for key in await self._session.scalars(
                select(LessonRow.id).where(
                    LessonRow.owner_id == owner_id, LessonRow.course_id.is_(None)
                )
            )
        }
        title = payload.lesson.get("title") if isinstance(payload.lesson, dict) else None
        slug = unique_slug(
            slugify(text_of(title, payload.default_locale), fallback="lesson"), taken
        )
        row = LessonRow(
            id=standalone_address(handle, slug),
            owner_id=owner_id,
            visibility=PRIVATE,
            locales=locales,
            default_locale=payload.default_locale,
            body={},
            texts={},
            version=0,
        )
        draft = {**payload.lesson, "id": slug} if isinstance(payload.lesson, dict) else None
        try:
            return await self._store(row, draft, owner_id, glossaries, dry_run=dry_run)
        except IntegrityError:
            await self._session.rollback()
            raise ConflictError(
                "a lesson of this name was created a moment ago; try again", code="try_again"
            ) from None

    async def save_lesson(
        self,
        lesson_id: str,
        payload: SaveStandaloneLessonIn,
        owner_id: uuid.UUID,
        *,
        dry_run: bool,
    ) -> SaveOut:
        """Change a standalone lesson."""
        glossaries = await self._reader.glossaries()
        row = await self._standalone(lesson_id, lock=True)
        if row is None or row.owner_id != owner_id:
            # The router has checked the owner; a save must never depend on that alone.
            raise NotFoundError("not found", code="lesson_not_found")
        locales = list(row.locales or [])
        if payload.base_revision != revision_of(lesson_documents(row), _lesson_paths(locales)):
            raise ConflictError(
                "this was changed by someone else since you opened it; "
                "reload and reapply your edits",
                code="content_changed",
            )
        return await self._store(row, payload.lesson, owner_id, glossaries, dry_run=dry_run)

    async def _store(
        self,
        row: LessonRow,
        draft: object,
        owner_id: uuid.UUID,
        glossaries: Glossaries,
        *,
        dry_run: bool,
    ) -> SaveOut:
        """Check a draft of this lesson and, unless dry-running, make it what is stored."""
        lesson_id = row.id
        where = f"lesson:{local(lesson_id)}"
        locales = list(row.locales or [])
        try:
            body, texts = from_draft(draft, locales)
        except DraftError as exc:
            raise _invalid(where, str(exc)) from exc
        if not isinstance(body, dict):
            raise _invalid(where, "a document must be an object")
        if body.get("id") != local(lesson_id):
            raise _invalid(where, "`id` cannot be changed")
        documents: Documents = {
            LESSON_DOCUMENT: body,
            **{standalone_i18n_path(locale): texts[locale] for locale in locales},
        }
        candidate = LessonRow(
            id=lesson_id, locales=locales, default_locale=row.default_locale, body=body, texts=texts
        )
        try:
            content = await checked(self._load, documents, candidate, glossaries)
        except ContentError as exc:
            await self._session.rollback()
            raise _from_content_error(exc) from exc
        problems = await checked(find_lesson_problems, content, lenient_translations=True)
        if any(problem.severity == "error" for problem in problems):
            await self._session.rollback()
            raise ContentInvalid(problems)

        if dry_run:
            await self._session.rollback()
        else:
            row.body = body
            row.texts = texts
            row.summary, row.search_text = lesson_summary(body, texts)
            row.version = (row.version or 0) + 1
            row.updated_at = utcnow()
            row.updated_by = owner_id
            self._session.add(row)
            await self._session.commit()
        return SaveOut(
            id=lesson_id,
            saved=not dry_run,
            revision=revision_of(documents, _lesson_paths(locales)),
            content_version=content.version,
            problems=[ProblemOut.of(problem) for problem in problems],
        )


def _lesson_paths(locales: Sequence[str]) -> list[str]:
    return [LESSON_DOCUMENT, *(standalone_i18n_path(locale) for locale in locales)]
