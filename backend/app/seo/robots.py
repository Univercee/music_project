"""robots.txt and sitemap.xml, one of each per host: a sitemap names addresses of its own host.

The team's hosts (admin., dev.) and an installation that may not be indexed close
everything. The front and learning keep out what is an account's own or a form: these
pages say `noindex` themselves too (pages.py), for the engines that come by a link.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from xml.sax.saxutils import escape

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.content.catalog_store import BLOCKED, PUBLIC, CourseRow, LessonRow
from app.help.models import STUDENT, HelpArticle
from app.seo.hosts import Place
from app.seo.texts import SITE_LOCALES

# Pages of an account, forms, and what is graded: never in an index.
FRONT_CLOSED = ("/login", "/register", "/forgot-password", "/reset-password", "/verify-email")
APP_CLOSED = (
    "/api/",
    "/history",
    "/studio",
    "/teaching",
    "/settings",
    "/join/",
    "/feedback",
    "/help/new",
    "/*/edit$",
    "/*/test$",
    "/*/topics/",
)


def robots(place: Place, *, indexing: bool) -> str:
    if not (indexing and place.for_search):
        return "User-agent: *\nDisallow: /\n"
    closed: list[str] = []
    if place.has_front:
        closed += FRONT_CLOSED
    if place.has_app:
        closed += APP_CLOSED
    else:
        closed.append("/api/")
    lines = ["User-agent: *", "Allow: /", *(f"Disallow: {path}" for path in closed)]
    lines += ["", f"Sitemap: {place.own_url}/sitemap.xml"]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- sitemap

_Entry = tuple[str, dict[str, str], datetime | None]


def _day(moment: datetime | None) -> str:
    return f"<lastmod>{moment.date().isoformat()}</lastmod>" if moment else ""


def _render(entries: list[_Entry]) -> str:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:xhtml="http://www.w3.org/1999/xhtml">',
    ]
    for url, alternates, updated in entries:
        links = "".join(
            f'<xhtml:link rel="alternate" hreflang="{locale}" href="{escape(other)}"/>'
            for locale, other in alternates.items()
        )
        lines.append(f"<url><loc>{escape(url)}</loc>{_day(updated)}{links}</url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def _each_language(
    base: str, locales: list[str] | tuple[str, ...], updated: datetime | None
) -> list[_Entry]:
    alternates = {locale: f"{base}?lang={locale}" for locale in locales}
    return [(url, alternates, updated) for url in alternates.values()]


async def sitemap(session: AsyncSession, place: Place) -> str:
    entries: list[_Entry] = []
    if place.has_front:
        for tail in ("", "privacy/"):
            alternates = {locale: f"{place.front_url}/{locale}/{tail}" for locale in SITE_LOCALES}
            entries += [(url, alternates, None) for url in alternates.values()]
    if place.has_app:
        entries += await _app_entries(session, place.app_url)
    return _render(entries)


def _listed(model: type[CourseRow] | type[LessonRow]) -> list[Any]:
    return [
        model.visibility == PUBLIC,
        model.archived.is_(False),
        model.moderation_state != BLOCKED,
    ]


async def _app_entries(session: AsyncSession, app_url: str) -> list[_Entry]:
    entries: list[_Entry] = []
    entries += _each_language(f"{app_url}/", SITE_LOCALES, None)
    entries += _each_language(f"{app_url}/glossary", SITE_LOCALES, None)
    entries += _each_language(f"{app_url}/help", SITE_LOCALES, None)

    articles: dict[str, list[tuple[str, datetime]]] = {}
    for slug, locale, updated in await session.execute(
        select(HelpArticle.slug, HelpArticle.locale, HelpArticle.updated_at)
        .where(HelpArticle.audience == STUDENT)
        .order_by(HelpArticle.position, HelpArticle.slug)
    ):
        articles.setdefault(slug, []).append((locale, updated))
    for slug, rows in articles.items():
        locales = [locale for locale, _ in rows if locale in SITE_LOCALES]
        entries += _each_language(f"{app_url}/help/{slug}", locales, max(at for _, at in rows))

    courses = await session.execute(
        select(CourseRow.id, CourseRow.summary, CourseRow.updated_at)
        .where(*_listed(CourseRow))
        .order_by(CourseRow.id)
    )
    for course_id, summary, updated in courses:
        locales = list(summary.get("locales") or [])
        entries += _each_language(f"{app_url}/{course_id}", locales, updated)
        lessons = await session.execute(
            select(LessonRow.id, LessonRow.updated_at)
            .where(LessonRow.course_id == course_id)
            .order_by(LessonRow.id)
        )
        for lesson_id, lesson_updated in lessons:
            entries += _each_language(f"{app_url}/{lesson_id}", locales, lesson_updated)

    standalone = await session.execute(
        select(LessonRow.id, LessonRow.locales, LessonRow.updated_at)
        .where(LessonRow.course_id.is_(None), *_listed(LessonRow))
        .order_by(LessonRow.id)
    )
    for lesson_id, locales, updated in standalone:
        entries += _each_language(f"{app_url}/{lesson_id}", list(locales or []), updated)
    return entries
