"""Editing use cases: show the course, hand out drafts, check and save them.

A save never writes anything the validator would reject: the changed documents are
laid over the current ones, the result is loaded and checked exactly as CI checks
the content directory, and only then stored. Saves to one course, from any replica,
are serialised by a lock on its row, so each one is validated against the latest
state; different courses are saved independently of each other.
"""

from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import uuid
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.authoring.checks import checked
from app.authoring.drafts import DraftError, from_draft, text_of, to_draft
from app.authoring.schemas import (
    ContentInvalid,
    ContentTreeOut,
    CourseDraftOut,
    LessonDraftOut,
    LessonNode,
    NewLessonIn,
    NewTopicIn,
    ProblemOut,
    PublicationOut,
    SaveCourseIn,
    SaveLessonIn,
    SaveOut,
    SaveTopicIn,
    TopicDraftOut,
    TopicNode,
)
from app.content.address import within
from app.content.catalog_store import (
    BLOCKED,
    CourseRow,
    get_course,
    read_course_documents,
    write_course_documents,
)
from app.content.reader import ContentReader
from app.content.repository import (
    COURSE_PATH,
    ContentBundle,
    ContentError,
    Documents,
    MemoryDocuments,
    course_i18n_path,
    lesson_i18n_path,
    lesson_path,
    load_bundle,
    topic_i18n_path,
    topic_path,
)
from app.content.validation import Problem, find_problems
from app.core.errors import ConflictError, NotFoundError
from app.core.slugs import slugify, unique_slug


def revision_of(documents: Documents, paths: Sequence[str]) -> str:
    """Fingerprint of a few documents: it changes when anyone saves one of them."""
    state = {path: documents.get(path) for path in paths}
    return hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()[:16]


def _course_paths(locales: Sequence[str]) -> list[str]:
    return [COURSE_PATH, *(course_i18n_path(locale) for locale in locales)]


def _topic_paths(topic_id: str, locales: Sequence[str]) -> list[str]:
    return [topic_path(topic_id), *(topic_i18n_path(topic_id, locale) for locale in locales)]


def _lesson_paths(topic_id: str, lesson_id: str, locales: Sequence[str]) -> list[str]:
    return [
        lesson_path(topic_id, lesson_id),
        *(lesson_i18n_path(topic_id, lesson_id, locale) for locale in locales),
    ]


def _invalid(where: str, message: str) -> ContentInvalid:
    return ContentInvalid([Problem(where, message)])


def _object(draft: Any, where: str) -> dict[str, Any]:
    if not isinstance(draft, dict):
        raise _invalid(where, "a document must be an object")
    return draft


def _field(draft: Any, name: str) -> Any:
    return draft.get(name) if isinstance(draft, dict) else None


class ContentEditor:
    """Edits one course.

    The course is named by its address. Its topics and lessons are named here as
    its documents name them, by the last part of theirs: the editor works on the
    documents. A new topic or lesson is named by the editor, after its title.
    """

    def __init__(
        self,
        session: AsyncSession,
        reader: ContentReader,
        course_id: str,
        before_new_lesson: Callable[[uuid.UUID], Awaitable[None]] | None = None,
    ) -> None:
        self._session = session
        self._reader = reader
        self._course_id = course_id
        # Refuses a new lesson when its author already owns as many as one may.
        self._before_new_lesson = before_new_lesson

    async def bundle(self) -> ContentBundle:
        """The course as it is stored right now: an editor must start from the latest state."""
        root = await self._reader.course_root(self._course_id)
        return (await self._reader.course(root)).bundle

    # ------------------------------------------------------------------------- read

    async def tree(self) -> ContentTreeOut:
        bundle = await self.bundle()
        locales = bundle.course.locales

        def title(bundle_id: str, key: str) -> dict[str, str]:
            return {locale: bundle.messages[bundle_id][locale].get(key, "") for locale in locales}

        course = await get_course(self._session, self._course_id)
        if course is None:
            raise NotFoundError("not found", code="course_not_found")
        return ContentTreeOut(
            id=self._course_id,
            publication=PublicationOut(
                visibility=course.visibility,
                archived=course.archived,
                moderation_state=course.moderation_state,
                moderation_note=course.moderation_note
                if course.moderation_state == BLOCKED
                else None,
            ),
            content_version=bundle.version,
            locales=locales,
            default_locale=bundle.course.default_locale,
            topics=[
                TopicNode(
                    id=topic_id,
                    title=title(f"topic:{topic_id}", topic.title),
                    retired=topic.retired,
                    lessons=[
                        LessonNode(
                            id=lesson_id,
                            title=title(f"lesson:{lesson_id}", bundle.lessons[lesson_id].title),
                            retired=bundle.lessons[lesson_id].retired,
                        )
                        for lesson_id in topic.lessons
                    ],
                )
                for topic_id, topic in bundle.topics.items()
            ],
        )

    async def course_draft(self) -> CourseDraftOut:
        bundle = await self.bundle()
        locales = bundle.course.locales
        return CourseDraftOut(
            revision=revision_of(bundle.documents, _course_paths(locales)),
            course=to_draft(
                bundle.documents[COURSE_PATH], bundle.course, bundle.messages["course"], locales
            ),
        )

    async def topic_draft(self, topic_id: str) -> TopicDraftOut:
        bundle = await self.bundle()
        if topic_id not in bundle.topics:
            raise NotFoundError(f"unknown topic: {topic_id}", code="topic_not_found")
        locales = bundle.course.locales
        return TopicDraftOut(
            revision=revision_of(bundle.documents, _topic_paths(topic_id, locales)),
            topic=to_draft(
                bundle.documents[topic_path(topic_id)],
                bundle.topics[topic_id],
                bundle.messages[f"topic:{topic_id}"],
                locales,
            ),
        )

    async def lesson_draft(self, lesson_id: str) -> LessonDraftOut:
        bundle = await self.bundle()
        if lesson_id not in bundle.lessons:
            raise NotFoundError(f"unknown lesson: {lesson_id}", code="lesson_not_found")
        locales = bundle.course.locales
        topic_id = bundle.lesson_topic[lesson_id]
        return LessonDraftOut(
            revision=revision_of(bundle.documents, _lesson_paths(topic_id, lesson_id, locales)),
            topic_id=topic_id,
            lesson=to_draft(
                bundle.documents[lesson_path(topic_id, lesson_id)],
                bundle.lessons[lesson_id],
                bundle.messages[f"lesson:{lesson_id}"],
                locales,
            ),
        )

    # ------------------------------------------------------------------------- save

    async def save_course(
        self, payload: SaveCourseIn, user_id: uuid.UUID, *, dry_run: bool
    ) -> SaveOut:
        """Change the course title, unlock mode and the order of topics."""
        course, documents, current = await self._begin()
        locales = current.course.locales
        paths = _course_paths(locales)
        self._check_base(payload.base_revision, documents, paths)

        body, texts = self._split(payload.course, locales, "course")
        fixed = {
            "id": current.course.id,
            "locales": current.course.locales,
            "defaultLocale": current.course.default_locale,
        }
        for key, value in fixed.items():
            if body.get(key) != value:
                raise _invalid("course", f"`{key}` cannot be changed in the editor")
        if sorted(body.get("topics", [])) != sorted(current.course.topics):
            raise _invalid("course", "topics can be reordered here, not added or removed")

        changes: Documents = {COURSE_PATH: body}
        changes |= {course_i18n_path(locale): texts[locale] for locale in locales}
        return await self._finish(
            course, documents, changes, {"course"}, paths, user_id, dry_run, self._course_id
        )

    async def create_topic(
        self, payload: NewTopicIn, user_id: uuid.UUID, *, dry_run: bool
    ) -> SaveOut:
        """Add a topic: empty, at the end of the course, named after its title."""
        course, documents, current = await self._begin()
        locales = current.course.locales
        topic_id = unique_slug(
            slugify(
                text_of(_field(payload.topic, "title"), current.course.default_locale),
                fallback="topic",
            ),
            current.topics,
        )
        where = f"topic:{topic_id}"
        body, texts = self._split({**_object(payload.topic, where), "id": topic_id}, locales, where)
        if body.get("lessons"):
            raise _invalid(where, "a new topic starts without lessons; add them afterwards")
        listing = copy.deepcopy(documents[COURSE_PATH])
        listing["topics"] = [*listing["topics"], topic_id]
        changes: Documents = {COURSE_PATH: listing, topic_path(topic_id): body}
        changes |= {topic_i18n_path(topic_id, locale): texts[locale] for locale in locales}
        paths = _topic_paths(topic_id, locales)
        return await self._finish(
            course, documents, changes, {where}, paths, user_id, dry_run, topic_id
        )

    async def save_topic(
        self, topic_id: str, payload: SaveTopicIn, user_id: uuid.UUID, *, dry_run: bool
    ) -> SaveOut:
        """Change a topic: its texts, its check, the order of its lessons."""
        course, documents, current = await self._begin()
        if topic_id not in current.topics:
            raise NotFoundError(f"unknown topic: {topic_id}", code="topic_not_found")
        locales = current.course.locales
        paths = _topic_paths(topic_id, locales)
        where = f"topic:{topic_id}"
        self._check_base(payload.base_revision, documents, paths)

        body, texts = self._split(payload.topic, locales, where)
        if body.get("id") != topic_id:
            raise _invalid(where, "`id` cannot be changed")
        if sorted(body.get("lessons", [])) != sorted(current.topics[topic_id].lessons):
            raise _invalid(where, "lessons can be reordered here, not added or removed")
        changes: Documents = {topic_path(topic_id): body}
        changes |= {topic_i18n_path(topic_id, locale): texts[locale] for locale in locales}
        return await self._finish(
            course, documents, changes, {where}, paths, user_id, dry_run, topic_id
        )

    async def create_lesson(
        self, payload: NewLessonIn, user_id: uuid.UUID, *, dry_run: bool
    ) -> SaveOut:
        """Add a lesson at the end of a topic, named after its title."""
        course, documents, current = await self._begin()
        locales = current.course.locales
        topic_id = payload.topic_id
        if topic_id not in current.topics:
            raise NotFoundError(f"unknown topic: {topic_id}", code="topic_not_found")
        if self._before_new_lesson is not None:
            await self._before_new_lesson(course.owner_id)
        lesson_id = unique_slug(
            slugify(
                text_of(_field(payload.lesson, "title"), current.course.default_locale),
                fallback="lesson",
            ),
            current.lessons,
        )
        where = f"lesson:{lesson_id}"
        body, texts = self._split(
            {**_object(payload.lesson, where), "id": lesson_id}, locales, where
        )
        topic = copy.deepcopy(documents[topic_path(topic_id)])
        topic["lessons"] = [*topic.get("lessons", []), lesson_id]
        changes: Documents = {topic_path(topic_id): topic, lesson_path(topic_id, lesson_id): body}
        changes |= {
            lesson_i18n_path(topic_id, lesson_id, locale): texts[locale] for locale in locales
        }
        paths = _lesson_paths(topic_id, lesson_id, locales)
        return await self._finish(
            course, documents, changes, {where}, paths, user_id, dry_run, lesson_id
        )

    async def save_lesson(
        self, lesson_id: str, payload: SaveLessonIn, user_id: uuid.UUID, *, dry_run: bool
    ) -> SaveOut:
        """Change a lesson of the course."""
        course, documents, current = await self._begin()
        if lesson_id not in current.lessons:
            raise NotFoundError(f"unknown lesson: {lesson_id}", code="lesson_not_found")
        locales = current.course.locales
        where = f"lesson:{lesson_id}"
        topic_id = current.lesson_topic[lesson_id]
        paths = _lesson_paths(topic_id, lesson_id, locales)
        self._check_base(payload.base_revision, documents, paths)

        body, texts = self._split(payload.lesson, locales, where)
        if body.get("id") != lesson_id:
            raise _invalid(where, "`id` cannot be changed")
        changes: Documents = {lesson_path(topic_id, lesson_id): body}
        changes |= {
            lesson_i18n_path(topic_id, lesson_id, locale): texts[locale] for locale in locales
        }
        return await self._finish(
            course, documents, changes, {where}, paths, user_id, dry_run, lesson_id
        )

    # ---------------------------------------------------------------------- helpers

    async def _begin(self) -> tuple[CourseRow, Documents, ContentBundle]:
        """Lock the course and read the state every later check is made against."""
        course = await get_course(self._session, self._course_id, lock=True)
        if course is None:
            raise NotFoundError(f"unknown course: {self._course_id}", code="course_not_found")
        glossaries = await self._reader.glossaries()
        documents = {
            **await read_course_documents(self._session, course),
            **glossaries.documents,
        }
        return course, documents, await asyncio.to_thread(load_bundle, MemoryDocuments(documents))

    @staticmethod
    def _split(draft: Any, locales: Sequence[str], where: str) -> tuple[dict[str, Any], Any]:
        try:
            body, texts = from_draft(draft, locales)
        except DraftError as exc:
            raise _invalid(where, str(exc)) from exc
        if not isinstance(body, dict):
            raise _invalid(where, "a document must be an object")
        return body, texts

    @staticmethod
    def _check_base(base_revision: str | None, documents: Documents, paths: Sequence[str]) -> None:
        if base_revision != revision_of(documents, paths):
            raise ConflictError(
                "this was changed by someone else since you opened it; "
                "reload and reapply your edits",
                code="content_changed",
            )

    async def _finish(
        self,
        course: CourseRow,
        documents: Documents,
        changes: Documents,
        owners: set[str],
        paths: Sequence[str],
        user_id: uuid.UUID,
        dry_run: bool,
        saved: str,
    ) -> SaveOut:
        """Validate the content as it would be after the change; store it unless dry-running.

        `saved` is what the change is about: the course's address, or the name of a
        topic or lesson in it.
        """
        candidate = {**documents, **changes}
        try:
            # Loading and checking run generators and graders: CPU work, off the event
            # loop and only a few at a time (see checks.py).
            bundle = await checked(load_bundle, MemoryDocuments(candidate))
        except ContentError as exc:
            await self._session.rollback()
            raise ContentInvalid(
                [Problem(*fault.partition(": ")[::2]) for fault in exc.problems]
            ) from exc
        problems = await checked(find_problems, bundle, owners=owners, lenient_translations=True)
        if any(problem.severity == "error" for problem in problems):
            await self._session.rollback()
            raise ContentInvalid(problems)

        if dry_run:
            await self._session.rollback()
        else:
            await write_course_documents(self._session, course, changes, user_id)
            await self._session.commit()
        return SaveOut(
            id=saved if saved == self._course_id else within(self._course_id, saved),
            saved=not dry_run,
            revision=revision_of(candidate, paths),
            content_version=bundle.version,
            problems=[ProblemOut.of(problem) for problem in problems],
        )
