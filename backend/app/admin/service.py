"""Editing use cases: show the course, hand out drafts, check and save them.

A save never writes anything the validator would reject: the changed documents are
laid over the current ones, the result is loaded and checked exactly as CI checks
the content directory, and only then stored. Saves from any replica are serialised
by the content write lock, so each one is validated against the latest state.
"""

from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.admin.drafts import DraftError, from_draft, to_draft
from app.admin.schemas import (
    ContentInvalid,
    ContentTreeOut,
    CourseDraftOut,
    LessonDraftOut,
    LessonNode,
    ProblemOut,
    SaveCourseIn,
    SaveLessonIn,
    SaveOut,
    SaveTopicIn,
    TopicDraftOut,
    TopicNode,
)
from app.content.provider import ContentProvider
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
from app.content.store import lock_for_write, read_documents, write_documents
from app.content.validation import Problem, find_problems
from app.core.errors import ConflictError, NotFoundError


def _revision(documents: Documents, paths: Sequence[str]) -> str:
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


class ContentEditor:
    def __init__(self, session: AsyncSession, provider: ContentProvider) -> None:
        self._session = session
        self._provider = provider

    async def bundle(self) -> ContentBundle:
        """The current content, never stale: an editor must start from the latest state."""
        return (await self._provider.get(fresh=True)).bundle

    # ------------------------------------------------------------------------- read

    async def tree(self) -> ContentTreeOut:
        bundle = await self.bundle()
        locales = bundle.course.locales

        def title(bundle_id: str, key: str) -> dict[str, str]:
            return {locale: bundle.messages[bundle_id][locale].get(key, "") for locale in locales}

        return ContentTreeOut(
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
            revision=_revision(bundle.documents, _course_paths(locales)),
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
            revision=_revision(bundle.documents, _topic_paths(topic_id, locales)),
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
            revision=_revision(bundle.documents, _lesson_paths(topic_id, lesson_id, locales)),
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
        documents, current = await self._begin()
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
        return await self._finish(documents, changes, {"course"}, paths, user_id, dry_run)

    async def save_topic(
        self, topic_id: str, payload: SaveTopicIn, user_id: uuid.UUID, *, dry_run: bool
    ) -> SaveOut:
        """Change a topic, or create it. A new topic starts empty, at the end of the course."""
        documents, current = await self._begin()
        locales = current.course.locales
        paths = _topic_paths(topic_id, locales)
        where = f"topic:{topic_id}"

        body, texts = self._split(payload.topic, locales, where)
        if body.get("id") != topic_id:
            raise _invalid(where, f"`id` must be {topic_id!r}")
        changes: Documents = {}
        if topic_id in current.topics:
            self._check_base(payload.base_revision, documents, paths)
            if sorted(body.get("lessons", [])) != sorted(current.topics[topic_id].lessons):
                raise _invalid(where, "lessons can be reordered here, not added or removed")
        else:
            if body.get("lessons"):
                raise _invalid(where, "a new topic starts without lessons; add them afterwards")
            course = copy.deepcopy(documents[COURSE_PATH])
            course["topics"] = [*course["topics"], topic_id]
            changes[COURSE_PATH] = course

        changes[topic_path(topic_id)] = body
        changes |= {topic_i18n_path(topic_id, locale): texts[locale] for locale in locales}
        return await self._finish(documents, changes, {where}, paths, user_id, dry_run)

    async def save_lesson(
        self, lesson_id: str, payload: SaveLessonIn, user_id: uuid.UUID, *, dry_run: bool
    ) -> SaveOut:
        """Change a lesson, or create it at the end of the topic named in the payload."""
        documents, current = await self._begin()
        locales = current.course.locales
        where = f"lesson:{lesson_id}"

        body, texts = self._split(payload.lesson, locales, where)
        if body.get("id") != lesson_id:
            raise _invalid(where, f"`id` must be {lesson_id!r}")
        changes: Documents = {}
        if lesson_id in current.lessons:
            topic_id = current.lesson_topic[lesson_id]
            paths = _lesson_paths(topic_id, lesson_id, locales)
            self._check_base(payload.base_revision, documents, paths)
        else:
            topic_id = payload.topic_id or ""
            if topic_id not in current.topics:
                raise NotFoundError(f"unknown topic: {topic_id}", code="topic_not_found")
            paths = _lesson_paths(topic_id, lesson_id, locales)
            topic = copy.deepcopy(documents[topic_path(topic_id)])
            topic["lessons"] = [*topic.get("lessons", []), lesson_id]
            changes[topic_path(topic_id)] = topic

        changes[lesson_path(topic_id, lesson_id)] = body
        changes |= {
            lesson_i18n_path(topic_id, lesson_id, locale): texts[locale] for locale in locales
        }
        return await self._finish(documents, changes, {where}, paths, user_id, dry_run)

    # ---------------------------------------------------------------------- helpers

    async def _begin(self) -> tuple[Documents, ContentBundle]:
        """Take the write lock and read the state every later check is made against."""
        await lock_for_write(self._session)
        documents = await read_documents(self._session)
        return documents, await asyncio.to_thread(load_bundle, MemoryDocuments(documents))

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
        if base_revision != _revision(documents, paths):
            raise ConflictError(
                "this was changed by someone else since you opened it; "
                "reload and reapply your edits",
                code="content_changed",
            )

    async def _finish(
        self,
        documents: Documents,
        changes: Documents,
        owners: set[str],
        paths: Sequence[str],
        user_id: uuid.UUID,
        dry_run: bool,
    ) -> SaveOut:
        """Validate the content as it would be after the change; store it unless dry-running."""
        candidate = {**documents, **changes}
        try:
            # Loading and checking run generators and graders: CPU work, off the event loop.
            bundle = await asyncio.to_thread(load_bundle, MemoryDocuments(candidate))
        except ContentError as exc:
            await self._session.rollback()
            raise ContentInvalid(
                [Problem(*fault.partition(": ")[::2]) for fault in exc.problems]
            ) from exc
        problems = await asyncio.to_thread(
            find_problems, bundle, owners=owners, lenient_translations=True
        )
        if any(problem.severity == "error" for problem in problems):
            await self._session.rollback()
            raise ContentInvalid(problems)

        if dry_run:
            await self._session.rollback()
        else:
            await write_documents(self._session, changes, user_id)
            await self._session.commit()
            await self._provider.refresh()
        return SaveOut(
            saved=not dry_run,
            revision=_revision(candidate, paths),
            content_version=bundle.version,
            problems=[ProblemOut.of(problem) for problem in problems],
        )
