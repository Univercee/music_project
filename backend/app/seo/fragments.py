"""A page described for search engines (pages.py), written as the HTML the gateway puts into
the page it serves (nginx SSI; index.html and site/index.html say where):

- "meta": the title and the description. Empty for the front page unless the page "SEO"
  replaces its own: the gateway then keeps the built ones (the include's stub).
- "head": whether to index, the page's own address and its languages, the share cards,
  structured data, the verification codes, and what the counters need.
- "body": the words of the page, inside the element the application draws into.

Every text is escaped: titles and lessons are written by authors.
"""

from __future__ import annotations

import json
from html import escape
from typing import Any

from app.seo.hosts import Place
from app.seo.pages import Page
from app.seo.service import SeoSettings
from app.seo.texts import OG_LOCALES

# The element the application reads its counters from (frontend/src/shared/lib/analytics).
ANALYTICS_ELEMENT = "easymusic-analytics"


def _attr(value: str) -> str:
    return escape(value, quote=True)


def _json(value: Any) -> str:
    """JSON that cannot end the element it is in."""
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def meta(page: Page) -> str:
    lines: list[str] = []
    if page.title:
        lines.append(f"<title>{escape(page.title)}</title>")
    if page.description:
        lines.append(f'<meta name="description" content="{_attr(page.description)}" />')
    return "\n".join(lines)


def head(page: Page, place: Place, seo: SeoSettings, *, indexing: bool) -> str:
    lines: list[str] = []
    if not (indexing and page.index):
        lines.append('<meta name="robots" content="noindex, nofollow" />')
    if page.canonical:
        lines.append(f'<link rel="canonical" href="{_attr(page.canonical)}" />')
    for locale, url in page.alternates.items():
        lines.append(f'<link rel="alternate" hreflang="{locale}" href="{_attr(url)}" />')
    if page.canonical:
        lines.append(f'<meta property="og:url" content="{_attr(page.canonical)}" />')
    # The front page has its share cards in the built page; the application has none.
    if not page.landing and page.title:
        lines += [
            f'<meta property="og:type" content="{page.og_type}" />',
            f'<meta property="og:title" content="{_attr(page.title)}" />',
            f'<meta property="og:locale" content="{OG_LOCALES.get(page.locale, page.locale)}" />',
        ]
        if page.description:
            lines.append(f'<meta property="og:description" content="{_attr(page.description)}" />')
    if place.for_search:
        lines.append(
            f'<meta property="og:image" content="{_attr(place.front_url)}/og-image.png" />'
        )
        if seo.yandex_verification:
            lines.append(
                f'<meta name="yandex-verification" content="{_attr(seo.yandex_verification)}" />'
            )
        if seo.google_verification:
            lines.append(
                f'<meta name="google-site-verification" '
                f'content="{_attr(seo.google_verification)}" />'
            )
    if page.index:
        for data in page.structured:
            lines.append(f'<script type="application/ld+json">{_json(data)}</script>')
    counters = analytics(place, seo)
    if counters:
        # Data, not a script: the content policy allows it, and the application starts
        # the counter itself, and only after the visitor agrees.
        lines.append(
            f'<script type="application/json" id="{ANALYTICS_ELEMENT}">{_json(counters)}</script>'
        )
    return "\n".join(lines)


def analytics(place: Place, seo: SeoSettings) -> dict[str, Any] | None:
    """What the counters of this host need; None at the team's hosts and without any."""
    if not place.for_search or seo.yandex_metrika_id is None:
        return None
    return {"yandexMetrika": {"id": seo.yandex_metrika_id, "webvisor": seo.webvisor}}


def body(page: Page) -> str:
    """The words of the page, drawn plainly until the application replaces them."""
    if not page.body:
        return ""
    parts: list[str] = []
    in_list = False
    for tag, text, link in page.body:
        if tag == "li" and not in_list:
            parts.append("<ul>")
            in_list = True
        elif tag != "li" and in_list:
            parts.append("</ul>")
            in_list = False
        words = escape(text)
        if link:
            words = f'<a href="{_attr(link)}">{words}</a>'
        parts.append(f"<{tag}>{words}</{tag}>")
    if in_list:
        parts.append("</ul>")
    return (
        f'<main class="seo-page" lang="{page.locale}" data-server-rendered>'
        + "".join(parts)
        + "</main>"
    )
