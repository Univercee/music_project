"""Moderation use cases: open a case, decide it, lift a block, look things up."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import RefreshToken, User
from app.content.access import require_view
from app.content.catalog_store import BLOCKED, OK, UNDER_REVIEW, CourseRow, LessonRow
from app.content.hub import pick
from app.content.reader import ContentReader, ReaderDep
from app.core.authz import ROLE_GUEST, ROLE_ROOT, Subject, allowed, authorize
from app.core.db import SessionDep, utcnow
from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.moderation.models import (
    BLOCK,
    COURSE,
    DISMISS,
    LESSON,
    LIFT,
    OPEN,
    RESOLVED,
    USER,
    ModerationCase,
)
from app.moderation.policy import MODERATION
from app.moderation.schemas import (
    CaseIn,
    CaseOut,
    CasePageOut,
    DecisionIn,
    ModeratedUserOut,
    ModeratedUserPageOut,
    PersonOut,
    TargetOut,
)

MAX_PAGE = 50


def _not_found(kind: str) -> NotFoundError:
    return NotFoundError("not found", code=f"{kind}_not_found")


class ModerationService:
    def __init__(self, session: AsyncSession, reader: ContentReader) -> None:
        self._session = session
        self._reader = reader

    # ----------------------------------------------------------------------- submit

    async def submit(self, actor: Subject, data: CaseIn) -> CaseOut:
        """Hand a user or a piece of content over for a decision.

        Something already waiting for one gets no second case: the open one is
        returned. Content under review stays available; nothing has been decided.
        """
        authorize(actor, "submit", MODERATION, code="admin_required")
        kind: str
        if data.target_kind == USER:
            kind, key = USER, str((await self._reportable_user(actor, data.target_id)).id)
        else:
            content = await self._visible_content(actor, data.target_kind, data.target_id)
            kind, key = (COURSE if isinstance(content, CourseRow) else LESSON), content.id
            if content.moderation_state == BLOCKED:
                raise ConflictError("this is blocked already", code="already_blocked")

        existing = await self._open_case(kind, key)
        if existing is not None:
            return (await self._out(actor, [existing]))[0]

        case = ModerationCase(
            target_kind=kind, target_id=key, reason=data.reason.strip(), submitted_by=actor.id
        )
        self._session.add(case)
        if kind != USER:
            row = await self._content(kind, key, lock=True)
            if row is not None and row.moderation_state == OK:
                row.moderation_state = UNDER_REVIEW
        try:
            await self._session.commit()
        except IntegrityError:
            # Someone reported the same thing at the same moment: theirs is the case.
            await self._session.rollback()
            existing = await self._open_case(kind, key)
            if existing is None:
                raise
            case = existing
        return (await self._out(actor, [case]))[0]

    async def _reportable_user(self, actor: Subject, target_id: str) -> User:
        try:
            user_id = uuid.UUID(target_id)
        except ValueError:
            raise _not_found(USER) from None
        user = await self._session.get(User, user_id)
        # A guest is no account (auth/guests.py): nobody to report, nothing to block.
        if user is None or user.role == ROLE_GUEST:
            raise _not_found(USER)
        if user.id == actor.id:
            raise ConflictError("you cannot report yourself", code="own_account")
        if user.role == ROLE_ROOT:
            raise ForbiddenError("the root account is not moderated", code="root_immutable")
        if user.blocked_at is not None:
            raise ConflictError("this account is blocked already", code="already_blocked")
        return user

    async def _visible_content(
        self, actor: Subject, kind: str, target_id: str
    ) -> CourseRow | LessonRow:
        """The course or standalone lesson an id stands for, if the admin may see it.

        A lesson of a course stands for its course. An admin reports what they can
        see, like anyone: private content is not theirs to look through.
        """
        if kind == COURSE:
            root = await self._reader.course_root(target_id)
        else:
            root = await self._reader.lesson_root(target_id)
        require_view(actor, root)
        row = await self._content(root.kind, root.id)
        if row is None:
            raise _not_found(kind)
        return row

    async def _content(
        self, kind: str, key: str, *, lock: bool = False
    ) -> CourseRow | LessonRow | None:
        model: type[CourseRow] | type[LessonRow] = CourseRow if kind == COURSE else LessonRow
        statement = select(model).where(model.id == key)
        if lock:
            statement = statement.with_for_update()
        row: CourseRow | LessonRow | None = await self._session.scalar(statement)
        return row

    async def _open_case(self, kind: str, key: str) -> ModerationCase | None:
        case: ModerationCase | None = await self._session.scalar(
            select(ModerationCase).where(
                ModerationCase.target_kind == kind,
                ModerationCase.target_id == key,
                ModerationCase.status == OPEN,
            )
        )
        return case

    # ----------------------------------------------------------------------- decide

    async def decide(self, actor: Subject, case_id: uuid.UUID, data: DecisionIn) -> CaseOut:
        """Block what the case is about, or dismiss the case."""
        case = await self._session.scalar(
            select(ModerationCase).where(ModerationCase.id == case_id).with_for_update()
        )
        if case is None:
            raise _not_found("case")
        self._require_decider(actor, case.target_kind)
        if case.status != OPEN:
            raise ConflictError("this case is decided already", code="case_closed")

        note = (data.note or "").strip() or None
        if case.target_kind == USER:
            user = await self._session.get(User, uuid.UUID(case.target_id), with_for_update=True)
            if user is not None and data.decision == BLOCK:
                await self._block_user(user, note or case.reason)
        else:
            row = await self._content(case.target_kind, case.target_id, lock=True)
            if row is not None:
                row.moderation_state = BLOCKED if data.decision == BLOCK else OK
                row.moderation_note = (
                    (note or case.reason)[:2000] if data.decision == BLOCK else None
                )
                row.updated_at = utcnow()
        case.status = RESOLVED
        case.decision = data.decision if data.decision in (BLOCK, DISMISS) else DISMISS
        case.decided_by = actor.id
        case.decided_at = utcnow()
        case.note = note
        await self._session.commit()
        return (await self._out(actor, [case]))[0]

    async def lift(self, actor: Subject, kind: str, key: str, note: str | None) -> CaseOut:
        """Take a block back. Recorded as a case of its own, so the history shows it."""
        self._require_decider(actor, kind)
        if kind == USER:
            try:
                user = await self._session.get(User, uuid.UUID(key), with_for_update=True)
            except ValueError:
                user = None
            if user is None:
                raise _not_found(USER)
            if user.blocked_at is None:
                raise ConflictError("this account is not blocked", code="not_blocked")
            user.blocked_at = None
            user.blocked_reason = None
        else:
            row = await self._content(kind, key, lock=True)
            if row is None:
                raise _not_found(kind)
            if row.moderation_state != BLOCKED:
                raise ConflictError("this is not blocked", code="not_blocked")
            row.moderation_state = OK
            row.moderation_note = None
            row.updated_at = utcnow()
        now = utcnow()
        case = ModerationCase(
            target_kind=kind,
            target_id=key,
            reason="",
            status=RESOLVED,
            submitted_by=actor.id,
            created_at=now,
            decision=LIFT,
            decided_by=actor.id,
            decided_at=now,
            note=(note or "").strip() or None,
        )
        self._session.add(case)
        await self._session.commit()
        return (await self._out(actor, [case]))[0]

    @staticmethod
    def _require_decider(actor: Subject, target_kind: str) -> None:
        authorize(
            actor,
            "decide",
            MODERATION,
            target_kind,
            code="permission_required",
            message="deciding this takes a permission you do not have",
        )

    async def _block_user(self, user: User, reason: str) -> None:
        """Close an account: it cannot sign in, and every session of it ends now."""
        user.blocked_at = utcnow()
        user.blocked_reason = reason[:500]
        await self._session.execute(delete(RefreshToken).where(RefreshToken.user_id == user.id))

    # ------------------------------------------------------------------------- read

    async def cases(
        self, actor: Subject, *, status: str | None, kind: str | None, offset: int, limit: int
    ) -> CasePageOut:
        """Cases, newest first."""
        authorize(actor, "read", MODERATION, code="admin_required")
        limit = min(limit, MAX_PAGE)
        statement = select(ModerationCase).order_by(
            ModerationCase.created_at.desc(), ModerationCase.id
        )
        if status:
            statement = statement.where(ModerationCase.status == status)
        if kind:
            statement = statement.where(ModerationCase.target_kind == kind)
        rows = list(await self._session.scalars(statement.offset(offset).limit(limit + 1)))
        more = len(rows) > limit
        return CasePageOut(
            items=await self._out(actor, rows[:limit]),
            next_cursor=str(offset + limit) if more else None,
        )

    async def case(self, actor: Subject, case_id: uuid.UUID) -> CaseOut:
        authorize(actor, "read", MODERATION, code="admin_required")
        case = await self._session.get(ModerationCase, case_id)
        if case is None:
            raise _not_found("case")
        return (await self._out(actor, [case]))[0]

    async def users(
        self, actor: Subject, *, query: str | None, cursor: str | None, limit: int
    ) -> ModeratedUserPageOut:
        """Accounts an admin can report, by name or e-mail. Root is not among them, nor
        guests, which are no accounts (auth/guests.py)."""
        authorize(actor, "read", MODERATION, code="admin_required")
        limit = min(limit, MAX_PAGE)
        statement = (
            select(User)
            .where(User.role.not_in((ROLE_ROOT, ROLE_GUEST)), User.email_verified_at.is_not(None))
            .order_by(User.email)
            .limit(limit + 1)
        )
        if query:
            pattern = f"%{query.lower()}%"
            statement = statement.where(
                User.email.like(pattern) | func.lower(User.display_name).like(pattern)
            )
        if cursor:
            statement = statement.where(User.email > cursor)
        users = list(await self._session.scalars(statement))
        more = len(users) > limit
        users = users[:limit]
        open_cases = dict(
            (
                await self._session.execute(
                    select(ModerationCase.target_id, ModerationCase.id).where(
                        ModerationCase.target_kind == USER,
                        ModerationCase.status == OPEN,
                        ModerationCase.target_id.in_([str(user.id) for user in users]),
                    )
                )
            ).all()
        )
        return ModeratedUserPageOut(
            items=[
                ModeratedUserOut(
                    id=user.id,
                    display_name=user.display_name,
                    email=user.email,
                    role=user.role,
                    blocked=user.blocked_at is not None,
                    blocked_reason=user.blocked_reason,
                    open_case=open_cases.get(str(user.id)),
                )
                for user in users
            ],
            next_cursor=users[-1].email if more and users else None,
        )

    # ---------------------------------------------------------------------- output

    async def _out(self, actor: Subject, cases: list[ModerationCase]) -> list[CaseOut]:
        """Cases with what they are about and who was involved, looked up together."""
        user_ids = {uuid.UUID(c.target_id) for c in cases if c.target_kind == USER}
        people_ids = {
            person for c in cases for person in (c.submitted_by, c.decided_by) if person is not None
        }
        courses = await self._rows(
            CourseRow, [c.target_id for c in cases if c.target_kind == COURSE]
        )
        lessons = await self._rows(
            LessonRow, [c.target_id for c in cases if c.target_kind == LESSON]
        )
        people_ids |= {row.owner_id for row in courses.values()}
        people_ids |= {row.owner_id for row in lessons.values()}
        users = {
            user.id: user
            for user in await self._session.scalars(
                select(User).where(User.id.in_(user_ids | people_ids))
            )
        }

        def person(key: uuid.UUID | None) -> PersonOut | None:
            user = users.get(key) if key is not None else None
            return PersonOut(id=user.id, name=user.display_name) if user else None

        def target(case: ModerationCase) -> TargetOut:
            kind: Any = case.target_kind
            if kind == USER:
                user = users.get(uuid.UUID(case.target_id))
                if user is None:
                    return TargetOut(
                        kind=kind, id=case.target_id, label="", blocked=False, exists=False
                    )
                return TargetOut(
                    kind=kind,
                    id=case.target_id,
                    label=user.display_name,
                    email=user.email,
                    blocked=user.blocked_at is not None,
                )
            row = (courses if kind == COURSE else lessons).get(case.target_id)
            if row is None:
                return TargetOut(
                    kind=kind, id=case.target_id, label="", blocked=False, exists=False
                )
            titles = row.summary.get("title") or {}
            default = (
                row.summary.get("defaultLocale")
                if isinstance(row, CourseRow)
                else row.default_locale
            )
            return TargetOut(
                kind=kind,
                id=case.target_id,
                label=pick(titles, default or "en", default) or case.target_id,
                owner=person(row.owner_id),
                blocked=row.moderation_state == BLOCKED,
            )

        return [
            CaseOut(
                id=case.id,
                target=target(case),
                reason=case.reason,
                status=case.status,
                submitted_by=person(case.submitted_by),
                created_at=case.created_at,
                decision=case.decision,
                decided_by=person(case.decided_by),
                decided_at=case.decided_at,
                note=case.note,
                can_decide=allowed(actor, "decide", MODERATION, case.target_kind),
            )
            for case in cases
        ]

    async def _rows[Row: (CourseRow, LessonRow)](
        self, model: type[Row], keys: list[str]
    ) -> dict[str, Row]:
        if not keys:
            return {}
        rows = await self._session.scalars(select(model).where(model.id.in_(keys)))
        return {row.id: row for row in rows}


def get_moderation_service(session: SessionDep, reader: ReaderDep) -> ModerationService:
    return ModerationService(session, reader)


ModerationDep = Annotated[ModerationService, Depends(get_moderation_service)]
