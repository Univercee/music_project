"""Addresses: `/{author}/{course}/{lesson}` shares the root of the site with every
other page, so the first word of each of those pages must be one no author can have."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.auth.handles import MAX_LENGTH, MIN_LENGTH, RESERVED, handle_base, problem_with
from app.content.address import (
    NO_COURSE,
    course_address,
    handle_of,
    lesson_address,
    local,
    standalone_address,
    within,
)
from app.core.schema import SLUG_PATTERN

ROOT = Path(__file__).resolve().parents[2]
ROUTER = ROOT / "frontend" / "src" / "app" / "router.tsx"
LOCALES = ROOT / "frontend" / "src" / "shared" / "lib" / "locales.ts"


def first_words_of_pages() -> set[str]:
    """The first part of every path the frontend's router knows, parameters aside."""
    paths = re.findall(r"path: '(/[^']*)'", ROUTER.read_text("utf-8"))
    assert len(paths) > 20, "the router's paths were not found: has its shape changed?"
    words = {path.split("/")[1] for path in paths}
    return {word for word in words if word and not word.startswith(":")}


def test_no_handle_can_be_the_first_word_of_a_page() -> None:
    pages = first_words_of_pages()
    assert {"studio", "help", "login", "settings"} <= pages
    assert pages <= RESERVED, f"reserve these in app/auth/handles.py: {sorted(pages - RESERVED)}"


def languages() -> list[str]:
    """The languages of the installation, as frontend/src/shared/lib/locales.ts lists them."""
    found = re.search(r"LOCALES = \[([^\]]*)\]", LOCALES.read_text("utf-8"))
    assert found, "the list of languages was not found: has locales.ts changed shape?"
    listed = re.findall(r"'([^']+)'", found.group(1))
    assert {"en", "ru"} <= set(listed)
    return listed


def test_the_static_site_is_no_handle_either() -> None:
    """The landing and other static pages are at /{language}/..., and lead into the
    application through /learn (frontend/site, infra/gateway)."""
    for language in languages():
        assert len(language) < MIN_LENGTH or language in RESERVED, language
    assert "learn" in RESERVED


def test_the_servers_of_the_static_site_know_every_language() -> None:
    """nginx cannot read locales.ts, so the languages are spelled out in its files:
    a page per language (`location ~ ^/(en|ru|zh)`), the cookie of the one chosen, and
    the browser's own. A language added to the list and not there gets a 404."""
    expected = set(languages())
    for path in (ROOT / "frontend" / "nginx.conf", ROOT / "infra" / "gateway" / "hosts.conf"):
        text = path.read_text("utf-8")
        alternatives = re.findall(r"\(((?:[a-z]{2,3}\|)+[a-z]{2,3})\)", text)
        assert alternatives, f"{path.name}: no list of languages was found"
        for found in alternatives:
            assert set(found.split("|")) == expected, f"{path.name}: ({found})"
    gateway = (ROOT / "infra" / "gateway" / "hosts.conf").read_text("utf-8")
    browser = re.search(r"map \$http_accept_language \$browser_language \{(.*?)\}", gateway, re.S)
    assert browser, "hosts.conf: the language of the browser is not looked up any more"
    # English is the default; every other language is recognised in Accept-Language.
    assert set(re.findall(r'"~\*\^(\w+)"', browser[1])) == expected - {"en"}


def test_search_engines_are_told_of_every_language() -> None:
    """The backend writes the pages' languages for search engines (app/seo/texts.py), and
    the build the share cards of the static site (site/plugin.ts): the same list."""
    from app.seo.texts import _WORDS, OG_LOCALES, SITE_LOCALES

    expected = set(languages())
    assert set(SITE_LOCALES) == expected
    assert set(OG_LOCALES) == expected
    assert set(_WORDS) == expected
    plugin = (ROOT / "frontend" / "site" / "plugin.ts").read_text("utf-8")
    cards = re.search(r"OG_LOCALES: Record<Locale, string> = \{([^}]*)\}", plugin)
    assert cards, "site/plugin.ts: the languages of the share cards were not found"
    assert set(re.findall(r"(\w+): '", cards[1])) == expected
    for locale in expected:
        assert (ROOT / "frontend" / "public" / "locales" / locale / "seo.json").is_file(), locale


def test_what_the_gateway_serves_beside_the_pages_is_reserved_too() -> None:
    assert {"api", "assets", "locales"} <= RESERVED
    for word in RESERVED:
        assert problem_with(word) == "reserved"
        # A name that is one of them gets a handle that is not.
        assert re.fullmatch(SLUG_PATTERN, word), word
    assert problem_with("anna") is None


@pytest.mark.parametrize(
    ("name", "base"),
    [
        ("Anna Karenina", "anna-karenina"),
        ("Анна", "anna"),
        ("  Dr. O'Neil  ", "dr-o-neil"),
        ("三和弦", "user"),
        ("Ян", "yan"),
        ("Bo", "bo-user"),  # too short to be a handle by itself
        ("x" * 80, "x" * 28),  # room is left for a number
    ],
)
def test_a_handle_starts_from_the_name(name: str, base: str) -> None:
    assert handle_base(name) == base
    assert MIN_LENGTH <= len(base) <= MAX_LENGTH and re.fullmatch(SLUG_PATTERN, base)


def test_addresses_are_put_together_and_taken_apart() -> None:
    course = course_address("anna", "solfeggio")
    lesson = within(course, "intervals")
    alone = standalone_address("anna", "intervals")
    assert (course, lesson, alone) == (
        "anna/solfeggio",
        "anna/solfeggio/intervals",
        "anna/-/intervals",
    )
    # A request names a lesson the same way wherever it lives.
    assert lesson_address("anna", "solfeggio", "intervals") == lesson
    assert lesson_address("anna", NO_COURSE, "intervals") == alone
    assert [local(address) for address in (course, lesson, alone)] == [
        "solfeggio",
        "intervals",
        "intervals",
    ]
    assert {handle_of(address) for address in (course, lesson, alone)} == {"anna"}
    # "-" is not a slug, so no course can be called that and be mistaken for none.
    assert not re.fullmatch(SLUG_PATTERN, NO_COURSE)
