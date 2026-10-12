"""Attempt use cases: start (get or create), answer, finish."""

from __future__ import annotations

import secrets
import uuid
from random import Random
from typing import Annotated

from fastapi import Depends
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.attempts.builder import build_snapshot, bundle_id_for, lesson_id_of, plan_for
from app.attempts.hooks import finish_hooks
from app.attempts.models import ABANDONED, FINISHED, IN_PROGRESS, Attempt, AttemptAnswer
from app.attempts.schemas import (
    AnswerIn,
    AnswerOut,
    AttemptItemOut,
    AttemptOut,
    AttemptStart,
    ItemResult,
)
from app.content.access import Root, require_view
from app.content.reader import ContentReader, ReaderDep
from app.content.service import Scope
from app.core import metrics
from app.core.authz import Subject
from app.core.db import SessionDep, utcnow
from app.core.errors import ConflictError, NotFoundError, UnprocessableError
from app.exercises import registry
from app.exercises.base import Translate, WrongAnswerKind
from app.exercises.types import ExerciseSpecModel
from app.music.pitch import MusicError
from app.progress.service import ProgressService, ProgressServiceDep

_SCORE_EPSILON = 1e-9


class AttemptService:
    def __init__(
        self, session: AsyncSession, reader: ContentReader, progress: ProgressService
    ) -> None:
        self._session = session
        self._reader = reader
        self._progress = progress

    # ------------------------------------------------------------------------ start

    async def start(self, subject: Subject, data: AttemptStart, lang: str | None) -> AttemptOut:
        """Return the learner's open attempt for this target, creating it if needed.

        Being "get or create" makes a page reload or a repeated request resume the
        same questions instead of dealing new ones. The target must be something the
        learner may see and, in a course, something that is already open to them;
        the author of the content is not held to that order.
        """
        user_id = subject.id
        root = await self._root_of(data.kind, data.target_id)
        require_view(subject, root)
        content = await self._reader.load(root)
        plan = plan_for(content, data.kind, data.target_id)
        if data.kind == "topic_check":
            await self._progress.require_check_open(subject, root, content, data.target_id)
        else:
            await self._progress.require_lesson_open(
                subject, root, content, lesson_id_of(data.kind, data.target_id)
            )

        attempt = await self._open_attempt(user_id, data.kind, data.target_id)
        if attempt is not None and data.restart:
            attempt.status = ABANDONED
            attempt.finished_at = utcnow()
            await self._session.flush()
            attempt = None
        if attempt is None:
            seed = secrets.randbits(62)
            snapshot = build_snapshot(content, plan, Random(seed))
            attempt = Attempt(
                user_id=user_id,
                kind=data.kind,
                target_id=data.target_id,
                root_kind=root.kind,
                root_id=root.id,
                content_version=content.version,
                seed=seed,
                items=snapshot.items,
                texts=snapshot.texts,
                feedback_mode=plan.feedback,
                pass_score=plan.pass_score,
            )
            self._session.add(attempt)
            try:
                await self._session.commit()
            except IntegrityError:
                # Another request created the open attempt first; use that one.
                await self._session.rollback()
                attempt = await self._open_attempt(user_id, data.kind, data.target_id)
                if attempt is None:
                    raise
        return await self._out(attempt, lang, content)

    async def get(self, user_id: uuid.UUID, attempt_id: uuid.UUID, lang: str | None) -> AttemptOut:
        return await self._out(await self._load(user_id, attempt_id), lang)

    # ----------------------------------------------------------------------- answer

    async def answer(
        self,
        user_id: uuid.UUID,
        attempt_id: uuid.UUID,
        data: AnswerIn,
        idempotency_key: str | None,
    ) -> AnswerOut:
        # The row lock serialises concurrent answers and a concurrent finish.
        attempt = await self._load(user_id, attempt_id, lock=True)
        specs = await self._specs(attempt)
        if data.item_index >= len(specs):
            raise NotFoundError("no such item in this attempt", code="item_not_found")
        spec = specs[data.item_index]

        row = await self._session.scalar(
            select(AttemptAnswer).where(
                AttemptAnswer.attempt_id == attempt.id,
                AttemptAnswer.item_index == data.item_index,
            )
        )
        if row is not None and idempotency_key and row.idempotency_key == idempotency_key:
            return AnswerOut(item_index=data.item_index, result=_result(attempt, spec, row))

        if attempt.status != IN_PROGRESS:
            raise ConflictError("this attempt is closed", code="attempt_closed")
        if row is not None and attempt.kind != "practice" and _reveals(attempt):
            # The correct answer has been shown; a second try would be meaningless.
            raise ConflictError("this item is already answered", code="already_answered")

        try:
            grade = registry.grade(spec, data.answer)
        except (WrongAnswerKind, MusicError) as exc:
            raise UnprocessableError(str(exc), code="invalid_answer") from exc

        if row is None:
            row = AttemptAnswer(attempt_id=attempt.id, item_index=data.item_index, tries=0)
            self._session.add(row)
        row.answer = data.answer.model_dump(mode="json", by_alias=True)
        row.score = grade.score
        row.is_correct = grade.correct
        row.details = grade.details
        row.tries = (row.tries or 0) + 1
        row.idempotency_key = idempotency_key
        row.answered_at = utcnow()
        await self._session.commit()
        return AnswerOut(item_index=data.item_index, result=_result(attempt, spec, row))

    # ----------------------------------------------------------------------- finish

    async def finish(
        self, user_id: uuid.UUID, attempt_id: uuid.UUID, lang: str | None
    ) -> AttemptOut:
        """Close the attempt, score it and merge the result into progress.

        Unanswered items count as zero. Finishing twice returns the same result.
        """
        attempt = await self._load(user_id, attempt_id, lock=True)
        if attempt.status == ABANDONED:
            raise ConflictError("this attempt was replaced by a newer one", code="attempt_closed")
        if attempt.status == IN_PROGRESS:
            answers = await self._answers(attempt.id)
            total = len(attempt.items)
            score = sum(row.score for row in answers.values()) / total if total else 0.0
            attempt.status = FINISHED
            attempt.score = score
            attempt.passed = score + _SCORE_EPSILON >= attempt.pass_score
            attempt.finished_at = utcnow()
            if attempt.kind == "lesson_test":
                await self._progress.record_lesson_test(
                    user_id, attempt.target_id, score, attempt.passed
                )
            elif attempt.kind == "topic_check":
                await self._progress.record_topic_check(
                    user_id, attempt.target_id, score, attempt.passed
                )
            # Whatever else follows from finishing is saved with the result or not at all.
            for hook in finish_hooks():
                await hook(self._session, attempt)
            await self._session.commit()
            metrics.ATTEMPTS_FINISHED.labels(attempt.kind, str(attempt.passed).lower()).inc()
        return await self._out(attempt, lang)

    async def view_for_reviewer(self, attempt_id: uuid.UUID, lang: str | None) -> AttemptOut:
        """An attempt as its owner sees it, for someone it was sent to.

        Whether the asker is such a someone is for the caller to have checked: this
        does not look at who is asking.
        """
        attempt = await self._session.get(Attempt, attempt_id)
        if attempt is None:
            raise NotFoundError("attempt not found", code="attempt_not_found")
        return await self._out(attempt, lang)

    # ---------------------------------------------------------------------- helpers

    async def _root_of(self, kind: str, target_id: str) -> Root:
        """What a target belongs to: the course, or the lesson when it stands alone."""
        if kind == "topic_check":
            return await self._reader.topic_root(target_id)
        return await self._reader.lesson_root(lesson_id_of(kind, target_id))

    async def _content_of(self, attempt: Attempt) -> Scope | None:
        """The content an attempt was dealt from, as it is now, if it still exists.

        An attempt is complete in itself and outlives its content. The content is
        only looked at to pick a language and for attempts older than the snapshot
        of texts, so nothing here depends on the learner still having access to it.
        """
        try:
            return await self._reader.load(await self._root_of(attempt.kind, attempt.target_id))
        except NotFoundError:
            return None

    async def _open_attempt(self, user_id: uuid.UUID, kind: str, target_id: str) -> Attempt | None:
        return await self._session.scalar(
            select(Attempt).where(
                Attempt.user_id == user_id,
                Attempt.kind == kind,
                Attempt.target_id == target_id,
                Attempt.status == IN_PROGRESS,
            )
        )

    async def _load(self, user_id: uuid.UUID, attempt_id: uuid.UUID, lock: bool = False) -> Attempt:
        query = select(Attempt).where(Attempt.id == attempt_id, Attempt.user_id == user_id)
        if lock:
            query = query.with_for_update()
        attempt = await self._session.scalar(query)
        if attempt is None:
            raise NotFoundError("attempt not found", code="attempt_not_found")
        return attempt

    async def _answers(self, attempt_id: uuid.UUID) -> dict[int, AttemptAnswer]:
        rows = await self._session.scalars(
            select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt_id)
        )
        return {row.item_index: row for row in rows}

    async def _specs(self, attempt: Attempt) -> list[ExerciseSpecModel]:
        """Parse the stored snapshot.

        A snapshot written by an older release may no longer match the exercise
        schema. An open attempt in that state cannot be continued, so it is closed
        and the client is told to start again.
        """
        try:
            return [registry.parse_spec(item) for item in attempt.items]
        except ValidationError:
            if attempt.status == IN_PROGRESS:
                attempt.status = ABANDONED
                attempt.finished_at = utcnow()
                await self._session.commit()
            raise ConflictError(
                "this attempt predates a content update; start again", code="attempt_outdated"
            ) from None

    def _translator(self, attempt: Attempt, locale: str, content: Scope | None) -> Translate:
        """Texts as they read when the attempt began, so an edit cannot reword a question
        or blank an option under the learner. Attempts that predate the text snapshot
        fall back to the current content."""
        own: dict[str, dict[str, str]] = attempt.texts or {}
        preferred = own.get(locale, {})
        default = own.get(content.default_locale, {}) if content else {}
        current = (
            content.translator(
                bundle_id_for(attempt.kind, attempt.target_id), locale, keep_missing=False
            )
            if content
            else None
        )

        def translate(key: str | None) -> str | None:
            if key is None:
                return None
            found = preferred.get(key) or default.get(key)
            if found or current is None:
                # Content gone: any language the attempt kept is better than none.
                return found or next((texts[key] for texts in own.values() if texts.get(key)), None)
            return current(key)

        return translate

    async def _out(
        self, attempt: Attempt, lang: str | None, content: Scope | None = None
    ) -> AttemptOut:
        specs = await self._specs(attempt)
        answers = await self._answers(attempt.id)
        content = content or await self._content_of(attempt)
        locale = content.resolve_locale(lang) if content else (lang or "en")
        t = self._translator(attempt, locale, content)
        items = [
            AttemptItemOut(
                index=index,
                exercise=registry.to_public(spec, t),
                result=_result(attempt, spec, answers[index]) if index in answers else None,
            )
            for index, spec in enumerate(specs)
        ]
        return AttemptOut(
            id=attempt.id,
            kind=attempt.kind,
            target_id=attempt.target_id,
            status=attempt.status,
            feedback=attempt.feedback_mode,
            pass_score=attempt.pass_score,
            items=items,
            score=attempt.score,
            passed=attempt.passed,
            started_at=attempt.started_at,
            finished_at=attempt.finished_at,
        )


def _reveals(attempt: Attempt) -> bool:
    """Whether grades and solutions may be shown for this attempt right now."""
    return (
        attempt.kind == "practice"
        or attempt.feedback_mode == "immediate"
        or attempt.status == FINISHED
    )


def _result(attempt: Attempt, spec: ExerciseSpecModel, row: AttemptAnswer) -> ItemResult:
    answer = registry.parse_answer(row.answer)
    if not _reveals(attempt):
        return ItemResult(answer=answer, tries=row.tries, revealed=False)
    return ItemResult(
        answer=answer,
        tries=row.tries,
        revealed=True,
        score=row.score,
        correct=row.is_correct,
        solution=registry.solution(spec),
        details=row.details,
    )


def get_attempt_service(
    session: SessionDep, reader: ReaderDep, progress: ProgressServiceDep
) -> AttemptService:
    return AttemptService(session, reader, progress)


AttemptServiceDep = Annotated[AttemptService, Depends(get_attempt_service)]
