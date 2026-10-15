"""Documentation API: read by everybody, with an account or without, edited with `help.edit`."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path, Query, status

from app.auth.deps import MaybeUser, SubjectDep, subject_of
from app.core.schema import CamelModel
from app.help.schemas import ArticleIn, ArticleOut, HelpIndexOut
from app.help.service import HelpDep

router = APIRouter(prefix="/help", tags=["help"])

Slug = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
Locale = Annotated[str, Path(min_length=2, max_length=8, pattern=r"^[a-z]{2}(-[A-Z]{2})?$")]
LangQuery = Annotated[
    str | None, Query(max_length=16, description="Preferred language; falls back to English")
]


class OrderIn(CamelModel):
    slugs: list[str]


@router.get("", response_model=HelpIndexOut)
async def get_help_index(user: MaybeUser, service: HelpDep, lang: LangQuery = None) -> HelpIndexOut:
    """The table of contents. A student, and anybody without an account, sees the
    articles for students; a teacher and an editor see those for teachers as well."""
    return await service.index(subject_of(user), lang)


@router.put("/order", status_code=status.HTTP_204_NO_CONTENT)
async def order_help_articles(data: OrderIn, subject: SubjectDep, service: HelpDep) -> None:
    """Put the named articles in this order."""
    await service.move(subject, data.slugs)


@router.get("/{slug}", response_model=ArticleOut)
async def get_help_article(
    slug: Slug,
    user: MaybeUser,
    service: HelpDep,
    lang: LangQuery = None,
    exact: Annotated[
        bool, Query(description="Only this very language: no fallback to another")
    ] = False,
) -> ArticleOut:
    return await service.article(subject_of(user), slug, lang, exact=exact)


@router.put("/{slug}/{locale}", response_model=ArticleOut)
async def save_help_article(
    slug: Slug, locale: Locale, data: ArticleIn, subject: SubjectDep, service: HelpDep
) -> ArticleOut:
    """Create an article, add a translation, or change one. Needs `help.edit`."""
    return await service.save(subject, slug, locale, data)


@router.delete("/{slug}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_help_article(slug: Slug, subject: SubjectDep, service: HelpDep) -> None:
    """Remove an article in every language. Needs `help.edit`."""
    await service.delete(subject, slug, None)


@router.delete("/{slug}/{locale}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_help_translation(
    slug: Slug, locale: Locale, subject: SubjectDep, service: HelpDep
) -> None:
    """Remove one translation of an article. Needs `help.edit`."""
    await service.delete(subject, slug, locale)
