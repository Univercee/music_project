"""What search engines are told, without a database: words, hosts, robots.txt, fragments."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.content.models import Glossary
from app.core.config import Settings
from app.seo import fragments
from app.seo.hosts import place_of
from app.seo.pages import Asked, Page
from app.seo.robots import robots
from app.seo.service import SeoSettings
from app.seo.texts import blocks_of, note_name, site_locale, summary, with_words

GLOSSARIES = Path(__file__).resolve().parents[3] / "content" / "glossary"


def glossary(locale: str) -> Glossary:
    return Glossary.model_validate(
        json.loads((GLOSSARIES / f"{locale}.json").read_text(encoding="utf-8"))
    )


def test_notes_are_named_as_the_application_names_them() -> None:
    assert note_name("C4", glossary("en")) == "C4"
    assert note_name("C4", glossary("ru")) == "до первой октавы"
    assert note_name("F#", glossary("ru")) == "фа-диез"
    # Not a note: as it is.
    assert note_name("H9", glossary("ru")) == "H9"


def test_tokens_become_words_and_unknown_ones_their_value() -> None:
    text = "From {{note:C4}} a {{interval:m3}}; {{term:no-such-term}}."
    worded = with_words(text, glossary("en"))
    assert "{{" not in worded
    assert worded.startswith("From C4 a minor third")
    assert worded.endswith("; no-such-term.")
    assert with_words(text, None) == "From C4 a m3; no-such-term."


def test_markdown_is_taken_down_to_its_words() -> None:
    blocks = blocks_of(
        "## The staff\n\nFive **lines** and [four](https://x) spaces.\n"
        "Read from the bottom.\n\n- one\n- two\n\n---\n"
    )
    assert blocks == [
        ("heading", "The staff"),
        ("paragraph", "Five lines and four spaces. Read from the bottom."),
        ("item", "one"),
        ("item", "two"),
    ]


def test_a_summary_keeps_whole_words() -> None:
    assert summary(["Short."]) == "Short."
    long = summary(["word " * 60], limit=40)
    assert long.endswith("…")
    assert len(long) <= 40
    assert "wor…" not in long


@pytest.mark.parametrize(
    ("asked", "locale"), [("ru", "ru"), ("zh-CN", "zh"), ("de", "en"), (None, "en")]
)
def test_a_page_is_in_a_language_of_the_site(asked: str | None, locale: str) -> None:
    assert site_locale(asked) == locale


HOSTS = Settings(base_domain="example.com", public_url="https://example.com")
ONE = Settings(public_url="https://music.test")


def test_each_host_is_a_part_and_the_team_is_none_for_search() -> None:
    assert place_of("example.com", HOSTS).part == "front"
    assert place_of("app.example.com:443", HOSTS).part == "app"
    assert place_of("admin.example.com", HOSTS).part == "team"
    assert place_of("dev.example.com", HOSTS).part == "team"
    assert place_of("elsewhere.org", HOSTS).part == "team"
    assert place_of("anything", ONE).part == "single"
    assert place_of("app.example.com", HOSTS).app_url == "https://app.example.com"


def test_robots_close_the_team_and_what_is_an_accounts_own() -> None:
    assert robots(place_of("admin.example.com", HOSTS), indexing=True) == (
        "User-agent: *\nDisallow: /\n"
    )
    # Nothing at all where indexing is off.
    assert "Disallow: /\n" in robots(place_of("app.example.com", HOSTS), indexing=False)

    app = robots(place_of("app.example.com", HOSTS), indexing=True)
    assert "Allow: /" in app
    for closed in ("/studio", "/history", "/*/test$", "/*/topics/", "/join/"):
        assert f"Disallow: {closed}\n" in app
    assert "Disallow: /login" not in app
    assert app.endswith("Sitemap: https://app.example.com/sitemap.xml\n")

    front = robots(place_of("example.com", HOSTS), indexing=True)
    assert "Disallow: /login\n" in front
    assert "Disallow: /studio" not in front
    assert front.endswith("Sitemap: https://example.com/sitemap.xml\n")


def test_an_address_names_its_path_and_language() -> None:
    asked = Asked.of("/anna/solfeggio/intervals?lang=ru&utm=x")
    assert asked.parts == ["anna", "solfeggio", "intervals"]
    assert asked.lang == "ru"
    assert Asked.of("").path == "/"


def test_fragments_escape_what_authors_write() -> None:
    page = Page(
        locale="en",
        index=True,
        title='<script>"x"</script>',
        description="a & b",
        canonical="https://app.example.com/a/b?lang=en",
        body=[("h1", "<b>bold</b>", None), ("li", "one", "/a/b?lang=en"), ("p", "after", None)],
    )
    place = place_of("app.example.com", HOSTS)
    meta = fragments.meta(page)
    assert "<script>" not in meta
    assert "&lt;script&gt;" in meta
    assert 'content="a &amp; b"' in meta
    body = fragments.body(page)
    assert "&lt;b&gt;bold&lt;/b&gt;" in body
    assert '<ul><li><a href="/a/b?lang=en">one</a></li></ul><p>after</p>' in body

    seo = SeoSettings(yandex_metrika_id=123, yandex_verification="abc")
    head = fragments.head(page, place, seo, indexing=True)
    assert "noindex" not in head
    assert '<meta name="yandex-verification" content="abc" />' in head
    assert '"yandexMetrika":{"id":123,"webvisor":false}' in head
    # Closed: told so, whatever the page.
    assert 'content="noindex, nofollow"' in fragments.head(page, place, seo, indexing=False)


def test_the_team_hosts_get_no_counter_and_no_verification() -> None:
    seo = SeoSettings(yandex_metrika_id=123, google_verification="g")
    head = fragments.head(Page(), place_of("admin.example.com", HOSTS), seo, indexing=True)
    assert "noindex" in head
    assert "yandexMetrika" not in head
    assert "google-site-verification" not in head


def test_json_in_the_page_cannot_end_its_element() -> None:
    page = Page(index=True, structured=[{"name": "</script><script>alert(1)</script>"}])
    head = fragments.head(page, place_of("app.example.com", HOSTS), SeoSettings(), indexing=True)
    assert "</script><script>" not in head
    assert "\\u003c/script\\u003e" in head
