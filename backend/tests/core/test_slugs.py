"""Names for addresses, made from what people wrote."""

from __future__ import annotations

import re

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.core.schema import SLUG_PATTERN
from app.core.slugs import slugify, unique_slug


@pytest.mark.parametrize(
    ("text", "slug"),
    [
        ("Notes on the staff", "notes-on-the-staff"),
        ("  Major & minor:   triads!  ", "major-minor-triads"),
        ("Основы сольфеджио", "osnovy-solfedzhio"),
        ("Щёлкунчик, часть 2", "shchelkunchik-chast-2"),
        ("Їжак і ґанок", "yizhak-i-ganok"),
        ("Études élémentaires", "etudes-elementaires"),
        ("ＦＵＬＬ　ｗｉｄｔｈ", "full-width"),
        ("C# / Db", "c-db"),
        ("under_score.and.dots", "under-score-and-dots"),
    ],
)
def test_a_text_becomes_words_joined_by_hyphens(text: str, slug: str) -> None:
    assert slugify(text, fallback="lesson") == slug


@pytest.mark.parametrize("text", ["", "   ", "三和弦", "!!!", "—"])
def test_a_text_with_nothing_to_keep_falls_back(text: str) -> None:
    assert slugify(text, fallback="lesson") == "lesson"


def test_a_long_text_is_cut_at_a_word() -> None:
    long = "a very long title that goes on and on and on and on and on and on"
    slug = slugify(long, fallback="x", max_length=24)
    assert slug == "a-very-long-title-that"
    assert len(slug) <= 24 and not slug.endswith("-")
    # A single word longer than the limit is simply cut.
    assert slugify("x" * 80, fallback="x", max_length=24) == "x" * 24


@given(st.text(max_size=120))
def test_whatever_is_written_the_result_is_a_slug(text: str) -> None:
    slug = slugify(text, fallback="lesson")
    assert re.fullmatch(SLUG_PATTERN, slug) and len(slug) <= 48


def test_a_taken_name_is_numbered() -> None:
    assert unique_slug("intro", set()) == "intro"
    assert unique_slug("intro", {"intro"}) == "intro-2"
    assert unique_slug("intro", {"intro", "intro-2", "intro-3"}) == "intro-4"
    # The number fits inside the limit, at the cost of the end of the name.
    numbered = unique_slug("a" * 64, {"a" * 64}, max_length=64)
    assert numbered == "a" * 62 + "-2" and len(numbered) == 64


@given(st.text(max_size=60), st.sets(st.from_regex(r"[a-z]{1,6}(-[2-9])?", fullmatch=True)))
def test_a_unique_name_is_never_a_taken_one(text: str, taken: set[str]) -> None:
    slug = unique_slug(slugify(text, fallback="topic"), taken)
    assert slug not in taken and re.fullmatch(SLUG_PATTERN, slug)
