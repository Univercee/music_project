"""What a page is, for a search engine: found from its address.

The interface is drawn in the browser, so a crawler that runs no scripts would see an
empty page. The gateway asks this module for each page it serves (fragments.py) and puts
the answer into the HTML: the title, the description, which address is the page's own
(canonical) and which are the same page in other languages, whether to index it at all,
and the words of the page itself, which the application replaces when it starts.

Only what anybody may read without an account is described: the hub, public courses and
their lessons, public lessons that stand alone, the glossary and the help. Everything
else (a private course, the studio, a test, a page that does not exist) is `noindex`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, urlsplit

from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import subject_of
from app.content.access import Root, can_view
from app.content.hub import list_catalog
from app.content.models import Glossary
from app.content.provider import ContentCache, GlossaryProvider
from app.content.reader import ContentReader
from app.content.schemas import LessonOut, TheoryStepOut
from app.core.config import Settings
from app.core.errors import NotFoundError
from app.help.service import HelpService
from app.seo.hosts import Place
from app.seo.service import SeoSettings
from app.seo.texts import (
    DEFAULT_LOCALE,
    SITE_LOCALES,
    blocks_of,
    site_locale,
    summary,
    with_words,
    word,
)

# What a body is made of: (tag, text, link). Rendered and escaped by fragments.py.
Element = tuple[str, str, str | None]


@dataclass
class Page:
    """A page as search engines are told about it."""

    locale: str = DEFAULT_LOCALE
    index: bool = False
    title: str | None = None
    description: str | None = None
    # The page's own address, and the same page in each language it has.
    canonical: str | None = None
    alternates: dict[str, str] = field(default_factory=dict)
    og_type: str = "website"
    structured: list[dict[str, Any]] = field(default_factory=list)
    body: list[Element] = field(default_factory=list)
    # The front page: its title and description are in the built page, and replaced only
    # by what the page "SEO" writes (fragments.py, "meta").
    landing: bool = False


@dataclass(frozen=True)
class Asked:
    """The address of the page asked for: its path and the language in its query."""

    path: str
    lang: str | None

    @classmethod
    def of(cls, uri: str) -> Asked:
        parts = urlsplit(uri or "/")
        lang = parse_qs(parts.query).get("lang", [None])[0]
        return cls(parts.path or "/", lang)

    @property
    def parts(self) -> list[str]:
        return [part for part in self.path.split("/") if part]


class PageFinder:
    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        cache: ContentCache,
        glossaries: GlossaryProvider,
    ) -> None:
        self._session = session
        self._settings = settings
        # As anybody without an account reads: only what is public.
        self._reader = ContentReader(session, cache, glossaries)
        self._subject = subject_of(None)

    @property
    def _app_name(self) -> str:
        return self._settings.app_name

    def _titled(self, title: str) -> str:
        return f"{title} — {self._app_name}"

    async def find(self, place: Place, asked: Asked, seo: SeoSettings) -> Page:
        page = await self._find(place, asked, seo)
        if page.index and not seo.indexing_enabled:
            page.index = False
        return page

    async def _find(self, place: Place, asked: Asked, seo: SeoSettings) -> Page:
        if not place.for_search:
            return Page(locale=site_locale(asked.lang))
        parts = asked.parts
        if place.has_front and parts and parts[0] in SITE_LOCALES:
            if len(parts) == 1:
                return self._landing(place, parts[0], seo)
            if len(parts) == 2 and parts[1] == "privacy":
                return self._privacy(place, parts[0])
            return Page(locale=parts[0])
        if not place.has_app:
            return Page(locale=site_locale(asked.lang))
        try:
            return await self._app_page(place, asked, parts)
        except NotFoundError:
            return Page(locale=site_locale(asked.lang))

    # -------------------------------------------------------------------- the front

    def _front_alternates(self, place: Place, tail: str) -> dict[str, str]:
        return {locale: f"{place.front_url}/{locale}/{tail}" for locale in SITE_LOCALES}

    def _landing(self, place: Place, locale: str, seo: SeoSettings) -> Page:
        alternates = self._front_alternates(place, "")
        meta = seo.landing_meta.get(locale)
        return Page(
            locale=locale,
            index=True,
            landing=True,
            title=meta.title if meta and meta.title else None,
            description=meta.description if meta and meta.description else None,
            canonical=alternates[locale],
            alternates={**alternates, "x-default": f"{place.front_url}/"},
            structured=[
                {
                    "@context": "https://schema.org",
                    "@type": "WebSite",
                    "name": self._app_name,
                    "url": f"{place.front_url}/",
                    "inLanguage": list(SITE_LOCALES),
                },
                {
                    "@context": "https://schema.org",
                    "@type": "Organization",
                    "name": self._app_name,
                    "url": f"{place.front_url}/",
                },
            ],
        )

    def _privacy(self, place: Place, locale: str) -> Page:
        alternates = self._front_alternates(place, "privacy/")
        return Page(
            locale=locale,
            index=True,
            landing=True,
            canonical=alternates[locale],
            alternates=alternates,
        )

    # --------------------------------------------------------------- the application

    def _in_languages(self, place: Place, path: str, locales: tuple[str, ...]) -> dict[str, str]:
        base = f"{place.app_url}{path}"
        return {locale: f"{base}?lang={locale}" for locale in locales}

    async def _app_page(self, place: Place, asked: Asked, parts: list[str]) -> Page:
        match parts:
            case []:
                return await self._hub(place, asked)
            case ["glossary"]:
                return await self._glossary(place, asked)
            case ["help"]:
                return await self._help_index(place, asked)
            case ["help", slug] if slug != "new":
                return await self._help_article(place, asked, slug)
            case [author, course]:
                return await self._course(place, asked, f"{author}/{course}")
            case [author, course, lesson]:
                return await self._lesson(place, asked, f"{author}/{course}/{lesson}")
        return Page(locale=site_locale(asked.lang))

    async def _glossary_of(self, locale: str) -> Glossary | None:
        return (await self._reader.glossaries()).by_locale.get(locale)

    def _fixed(
        self, place: Place, asked: Asked, path: str, key: str, locales: tuple[str, ...]
    ) -> Page:
        locale = site_locale(asked.lang)
        if locale not in locales:
            locale = locales[0] if locales else DEFAULT_LOCALE
        alternates = self._in_languages(place, path, locales)
        return Page(
            locale=locale,
            index=True,
            title=self._titled(word(locale, f"{key}.title")),
            description=word(locale, f"{key}.description", app=self._app_name),
            canonical=alternates.get(locale),
            alternates=alternates,
        )

    async def _hub(self, place: Place, asked: Asked) -> Page:
        page = self._fixed(place, asked, "/", "hub", SITE_LOCALES)
        catalog = await list_catalog(
            self._session, locale=page.locale, query=None, offset=0, limit=50
        )
        page.body = [("h1", word(page.locale, "hub.title"), None)]
        page.body += [("p", word(page.locale, "hub.description"), None)]
        for item in catalog.items:
            page.body.append(("li", item.title, f"/{item.id}?lang={page.locale}"))
        return page

    async def _glossary(self, place: Place, asked: Asked) -> Page:
        known = (await self._reader.glossaries()).locales
        page = self._fixed(
            place,
            asked,
            "/glossary",
            "glossary",
            tuple(code for code in SITE_LOCALES if code in known),
        )
        glossary = await self._glossary_of(page.locale)
        page.body = [("h1", word(page.locale, "glossary.title"), None)]
        if glossary is not None:
            entries = sorted(glossary.terms.values(), key=lambda entry: entry.name.lower())
            for entry in entries:
                page.body.append(("h2", entry.name, None))
                page.body.append(("p", with_words(entry.definition, glossary), None))
        return page

    async def _help_index(self, place: Place, asked: Asked) -> Page:
        page = self._fixed(place, asked, "/help", "help", SITE_LOCALES)
        index = await HelpService(self._session).index(self._subject, page.locale)
        page.body = [("h1", word(page.locale, "help.title"), None)]
        for article in index.articles:
            page.body.append(("li", article.title, f"/help/{article.slug}?lang={article.locale}"))
        return page

    async def _help_article(self, place: Place, asked: Asked, slug: str) -> Page:
        lang = site_locale(asked.lang)
        article = await HelpService(self._session).article(self._subject, slug, lang)
        locales = tuple(locale for locale in article.locales if locale in SITE_LOCALES)
        alternates = self._in_languages(place, f"/help/{slug}", locales)
        glossary = await self._glossary_of(article.locale)
        blocks = blocks_of(with_words(article.body, glossary))
        page = Page(
            locale=article.locale,
            index=True,
            title=self._titled(article.title),
            description=summary([words for kind, words in blocks if kind != "heading"]),
            canonical=alternates.get(article.locale),
            alternates=alternates,
            og_type="article",
        )
        page.body = [("h1", article.title, None), *_elements(blocks)]
        return page

    def _public(self, root: Root) -> bool:
        return can_view(self._subject, root)

    async def _course(self, place: Place, asked: Asked, course_id: str) -> Page:
        root = await self._reader.course_root(course_id)
        if not self._public(root):
            return Page(locale=site_locale(asked.lang))
        content = await self._reader.course(root)
        locale = content.resolve_locale(asked.lang)
        out = content.course_out(locale)
        glossary = await self._glossary_of(locale)
        out = out.model_copy(update={"title": with_words(out.title, glossary)})
        name, _ = await self._reader.owner(root.owner_id)
        lessons = [lesson for topic in out.topics for lesson in topic.lessons]
        alternates = self._in_languages(place, f"/{course_id}", content.locales)
        description = word(locale, "course.description", title=out.title, lessons=len(lessons))
        page = Page(
            locale=locale,
            index=True,
            title=self._titled(out.title),
            description=description,
            canonical=alternates[locale],
            alternates=alternates,
            structured=[
                {
                    "@context": "https://schema.org",
                    "@type": "Course",
                    "name": out.title,
                    "description": description,
                    "inLanguage": locale,
                    "url": alternates[locale],
                    "isAccessibleForFree": True,
                    "provider": {
                        "@type": "Organization",
                        "name": name or self._app_name,
                        "url": f"{place.front_url}/",
                    },
                }
            ],
        )
        page.body = [("h1", out.title, None), ("p", description, None)]
        for topic in out.topics:
            page.body.append(("h2", with_words(topic.title, glossary), None))
            if topic.description:
                page.body.append(("p", with_words(topic.description, glossary), None))
            for lesson in topic.lessons:
                title = with_words(lesson.title, glossary)
                page.body.append(("li", title, f"/{lesson.id}?lang={locale}"))
        return page

    async def _lesson(self, place: Place, asked: Asked, lesson_id: str) -> Page:
        root = await self._reader.lesson_root(lesson_id)
        if not self._public(root):
            return Page(locale=site_locale(asked.lang))
        content = await self._reader.load(root)
        locale = content.resolve_locale(asked.lang)
        out: LessonOut = content.lesson_out(lesson_id, locale)
        course_title: str | None = None
        if out.course_id is not None:
            course = await self._reader.course(root)
            shown = {lesson for topic in course.structure().topics for lesson in topic.lessons}
            if lesson_id not in shown:
                return Page(locale=locale)
            course_title = course.course_out(locale).title
        glossary = await self._glossary_of(locale)
        out = out.model_copy(update={"title": with_words(out.title, glossary)})
        if course_title:
            course_title = with_words(course_title, glossary)
        elements, words = _lesson_text(out, glossary, word(locale, "lesson.practice"))
        alternates = self._in_languages(place, f"/{lesson_id}", content.locales)
        own = with_words(out.description, glossary) if out.description else None
        description = own or summary(words)
        resource: dict[str, Any] = {
            "@context": "https://schema.org",
            "@type": "LearningResource",
            "name": out.title,
            "description": description,
            "inLanguage": locale,
            "url": alternates[locale],
            "isAccessibleForFree": True,
            "learningResourceType": "lesson",
        }
        if out.course_id is not None and course_title:
            resource["isPartOf"] = {
                "@type": "Course",
                "name": course_title,
                "url": f"{place.app_url}/{out.course_id}?lang={locale}",
            }
        page = Page(
            locale=locale,
            index=True,
            title=self._titled(f"{out.title} · {course_title}" if course_title else out.title),
            description=description,
            canonical=alternates[locale],
            alternates=alternates,
            og_type="article",
            structured=[resource],
        )
        page.body = [("h1", out.title, None)]
        if out.course_id is not None and course_title:
            page.body.append(
                (
                    "nav",
                    f"{word(locale, 'lesson.course')}: {course_title}",
                    f"/{out.course_id}?lang={locale}",
                )
            )
        if own:
            page.body.append(("p", own, None))
        page.body += elements
        return page


def _elements(blocks: list[tuple[str, str]]) -> list[Element]:
    tags = {"heading": "h3", "item": "li", "paragraph": "p"}
    return [(tags[kind], words, None) for kind, words in blocks]


def _lesson_text(
    lesson: LessonOut, glossary: Glossary | None, practice: str
) -> tuple[list[Element], list[str]]:
    """The steps of a lesson as headings and words, and its words alone for a description."""
    elements: list[Element] = []
    words: list[str] = []
    for step in lesson.steps:
        if isinstance(step, TheoryStepOut):
            if step.title:
                elements.append(("h2", with_words(step.title, glossary), None))
            for block in step.blocks:
                text = getattr(block, "text", None) or getattr(block, "caption", None)
                if not text:
                    continue
                blocks = blocks_of(with_words(text, glossary))
                elements += _elements(blocks)
                words += [line for kind, line in blocks if kind != "heading"]
        elif step.title:
            elements.append(("h2", f"{practice}: {with_words(step.title, glossary)}", None))
    return elements, words
