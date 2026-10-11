"""Reading the documentation and editing it."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import Subject, allowed, authorize
from app.core.db import SessionDep, utcnow
from app.core.errors import ConflictError, NotFoundError
from app.help.models import AUDIENCES, HelpArticle
from app.help.policy import HELP, audiences_of
from app.help.schemas import ArticleIn, ArticleOut, ArticleSummaryOut, HelpIndexOut

FALLBACK_LOCALE = "en"


def pick(rows: list[HelpArticle], lang: str | None) -> HelpArticle:
    """The row to show a reader of this language: theirs, else English, else any."""
    by_locale = {row.locale: row for row in rows}
    base = (lang or "").split("-")[0].lower()
    for locale in (lang, base, FALLBACK_LOCALE):
        if locale and locale in by_locale:
            return by_locale[locale]
    return by_locale[min(by_locale)]


class HelpService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def index(self, subject: Subject, lang: str | None) -> HelpIndexOut:
        """The table of contents: the articles this account is shown, in order."""
        rows = await self._session.scalars(
            select(HelpArticle).where(HelpArticle.audience.in_(audiences_of(subject)))
        )
        by_slug: dict[str, list[HelpArticle]] = {}
        for row in rows:
            by_slug.setdefault(row.slug, []).append(row)
        shown = [pick(group, lang) for group in by_slug.values()]
        shown.sort(key=lambda row: (AUDIENCES.index(row.audience), row.position, row.slug))
        return HelpIndexOut(
            articles=[
                ArticleSummaryOut(
                    slug=row.slug,
                    audience=row.audience,
                    position=row.position,
                    title=row.title,
                    locale=row.locale,
                )
                for row in shown
            ],
            can_edit=allowed(subject, "edit", HELP),
        )

    async def _rows(self, slug: str, *, lock: bool = False) -> list[HelpArticle]:
        statement = select(HelpArticle).where(HelpArticle.slug == slug)
        if lock:
            statement = statement.with_for_update()
        return list(await self._session.scalars(statement))

    async def article(
        self, subject: Subject, slug: str, lang: str | None, *, exact: bool = False
    ) -> ArticleOut:
        """An article in the reader's language, or the nearest one it has.

        With `exact`, only that very language will do: an editor asks for the
        translation they are about to change, not for a stand-in.
        """
        rows = await self._rows(slug)
        if not rows:
            raise NotFoundError("not found", code="help_not_found")
        # An article for another audience does not exist for the asker.
        authorize(subject, "view", HELP, rows[0].audience, hidden=True, code="help_not_found")
        if exact and lang not in {row.locale for row in rows}:
            raise NotFoundError("not found", code="help_not_found")
        return self._out(pick(rows, lang), rows, subject)

    async def save(self, subject: Subject, slug: str, locale: str, data: ArticleIn) -> ArticleOut:
        """Write an article in one language: a new article, a new translation, or an edit.

        An edit names the version it started from. If the row has moved on since,
        nothing is written and the editor is told, instead of one author silently
        undoing another.
        """
        authorize(subject, "edit", HELP, code="permission_required")
        rows = await self._rows(slug, lock=True)
        row = next((item for item in rows if item.locale == locale), None)
        if row is None:
            if data.base_version is not None:
                raise ConflictError("this translation was deleted meanwhile", code="help_conflict")
            row = HelpArticle(slug=slug, locale=locale, version=1)
            self._session.add(row)
            rows.append(row)
        else:
            if data.base_version != row.version:
                raise ConflictError(
                    "the article was changed meanwhile",
                    code="help_conflict",
                    details={"version": row.version},
                )
            row.version += 1
        row.title = data.title
        row.body = data.body
        row.updated_at = utcnow()
        row.updated_by = subject.id
        # Whom it is for and where it stands is one decision for every language.
        for item in rows:
            item.audience = data.audience
            item.position = data.position
        await self._session.commit()
        return self._out(row, rows, subject)

    async def delete(self, subject: Subject, slug: str, locale: str | None) -> None:
        """Remove one translation, or with no language the whole article."""
        authorize(subject, "edit", HELP, code="permission_required")
        statement = delete(HelpArticle).where(HelpArticle.slug == slug)
        if locale is not None:
            statement = statement.where(HelpArticle.locale == locale)
        removed = await self._session.execute(statement.returning(HelpArticle.locale))
        if not removed.all():
            raise NotFoundError("not found", code="help_not_found")
        await self._session.commit()

    async def move(self, subject: Subject, slugs: list[str]) -> None:
        """Put articles in this order: each gets its place in the list as its position."""
        authorize(subject, "edit", HELP, code="permission_required")
        for position, slug in enumerate(slugs):
            await self._session.execute(
                update(HelpArticle).where(HelpArticle.slug == slug).values(position=position)
            )
        await self._session.commit()

    @staticmethod
    def _out(row: HelpArticle, rows: list[HelpArticle], subject: Subject) -> ArticleOut:
        return ArticleOut(
            slug=row.slug,
            audience=row.audience,
            position=row.position,
            title=row.title,
            body=row.body,
            locale=row.locale,
            locales=sorted(item.locale for item in rows),
            version=row.version,
            updated_at=row.updated_at,
            can_edit=allowed(subject, "edit", HELP),
        )


def get_help_service(session: SessionDep) -> HelpService:
    return HelpService(session)


HelpDep = Annotated[HelpService, Depends(get_help_service)]
