"""The glossary of terms: definitions, the words a term is recognised by, `{{term:…}}`."""

from __future__ import annotations

import copy
import json
import logging
import shutil
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from pydantic import ValidationError

from app.auth.models import OFFICIAL_USER_ID
from app.content.catalog_store import get_course, write_course_documents
from app.content.models import Glossary
from app.content.repository import ContentBundle, ContentError, FsContentRepository
from app.content.seed import seed_content
from app.content.store import glossary_documents, read_glossaries, write_glossaries
from app.content.validation import (
    REQUIRED_TERMS,
    find_glossary_problems,
    find_token_problems,
    validate_bundle,
)
from app.core.config import Settings
from app.core.db import Database
from app.music.pitch import MusicError
from app.music.tokens import find_tokens, validate_token
from scripts.content_sync import import_glossaries

API = "/api/v1"
from tests.conftest import COURSE  # noqa: E402

LESSON = "topics/notation-basics/lessons/notes-on-the-staff"
SECTIONS = ("intervals", "chords", "scales", "durations", "terms")


def changed(bundle: ContentBundle, locale: str, change: Any) -> dict[str, Glossary]:
    """The repository's glossaries with one of them edited."""
    documents = copy.deepcopy(glossary_documents(bundle.documents))
    change(documents[f"glossary/{locale}.json"])
    return {
        path.removeprefix("glossary/").removesuffix(".json"): Glossary.model_validate(body)
        for path, body in documents.items()
    }


# ---------------------------------------------------------------- what a release ships


def test_every_term_of_the_repository_is_defined_in_every_language(bundle: ContentBundle) -> None:
    assert find_glossary_problems(bundle.glossaries) == []
    ids = {locale: set(glossary.terms) for locale, glossary in bundle.glossaries.items()}
    assert ids["en"] == ids["ru"] == ids["zh"]
    assert set(REQUIRED_TERMS) <= ids["en"]
    for glossary in bundle.glossaries.values():
        for section in SECTIONS:
            for term in getattr(glossary, section).values():
                assert term.definition and term.definition.strip()


def test_the_signs_are_recognised_by_their_symbols(bundle: ContentBundle) -> None:
    for glossary in bundle.glossaries.values():
        assert glossary.terms["sharp"].short == "♯" and "♯" in glossary.terms["sharp"].forms
        assert glossary.terms["flat"].short == "♭" and "♭" in glossary.terms["flat"].forms
        assert glossary.terms["natural"].short == "♮"
        assert "𝄪" in glossary.terms["double-sharp"].forms
        assert "𝄫" in glossary.terms["double-flat"].forms
        assert glossary.terms["sharp"].category == "accidentals"


# ----------------------------------------------------------------------- the model


def test_a_glossary_from_before_terms_existed_still_loads(bundle: ContentBundle) -> None:
    old = copy.deepcopy(bundle.documents["glossary/en.json"])
    del old["terms"]
    for section in SECTIONS[:-1]:
        for term in old[section].values():
            term.pop("definition", None)
            term.pop("forms", None)
    glossary = Glossary.model_validate(old)
    assert glossary.terms == {}
    assert glossary.intervals["m3"].definition is None and glossary.intervals["m3"].forms == []
    # It is incomplete, which a release may not be; a stored one only loses the hints.
    assert any(
        "terms lacks double-flat" in problem for problem in find_glossary_problems({"en": glossary})
    )


@pytest.mark.parametrize("form", ["sharps", "мал* терци*", "тональност*", "♯", "ключ* «соль»"])
def test_a_form_is_words_each_with_an_optional_short_ending(
    form: str, bundle: ContentBundle
) -> None:
    glossaries = changed(bundle, "en", lambda g: g["terms"]["sharp"].update(forms=[form]))
    assert glossaries["en"].terms["sharp"].forms == [form]


@pytest.mark.parametrize("form", ["", "*", "sha*rp", "sharp **", "two  spaces", "x" * 61])
def test_a_malformed_form_is_refused(form: str, bundle: ContentBundle) -> None:
    with pytest.raises(ValidationError):
        changed(bundle, "en", lambda g: g["terms"]["sharp"].update(forms=[form]))


@pytest.mark.parametrize(
    "change",
    [
        lambda g: g["terms"]["sharp"].pop("definition"),
        lambda g: g["terms"]["sharp"].update(definition=""),
        lambda g: g["terms"]["sharp"].pop("category"),
        lambda g: g["terms"]["sharp"].update(category="cooking"),
        lambda g: g["terms"].update({"Not A Slug": g["terms"]["sharp"]}),
        lambda g: g["terms"]["sharp"].update(colour="red"),
    ],
)
def test_an_entry_needs_a_definition_a_known_category_and_a_slug(
    change: Any, bundle: ContentBundle
) -> None:
    with pytest.raises(ValidationError):
        changed(bundle, "en", change)


# ------------------------------------------------------------------- the strict check


def test_a_release_needs_the_five_signs(bundle: ContentBundle) -> None:
    glossaries = changed(bundle, "ru", lambda g: g["terms"].pop("natural"))
    problems = find_glossary_problems(glossaries)
    assert "glossary [ru]: terms lacks natural" in problems
    # ...and the same terms in every language, so that a token works whatever the reader's.
    assert "glossary [ru]: terms of other languages are missing: natural" in problems


def test_a_term_one_language_lacks_is_reported(bundle: ContentBundle) -> None:
    glossaries = changed(bundle, "zh", lambda g: g["terms"].pop("tempo"))
    assert find_glossary_problems(glossaries) == [
        "glossary [zh]: terms of other languages are missing: tempo"
    ]


def test_a_term_without_a_definition_is_reported(bundle: ContentBundle) -> None:
    glossaries = changed(bundle, "en", lambda g: g["intervals"]["m3"].pop("definition"))
    assert find_glossary_problems(glossaries) == ["glossary [en]: interval:m3 has no definition"]
    blank = changed(bundle, "en", lambda g: g["scales"]["dorian"].update(definition="  "))
    assert find_glossary_problems(blank) == ["glossary [en]: scale:dorian has no definition"]


def test_a_word_cannot_mean_two_terms(bundle: ContentBundle) -> None:
    glossaries = changed(bundle, "en", lambda g: g["terms"]["flat"]["forms"].append("Sharps"))
    assert find_glossary_problems(glossaries) == [
        "glossary [en]: 'sharps' is a form of both term:sharp and term:flat"
    ]
    # A name counts as a form: an interval and a term cannot share one either.
    clash = changed(bundle, "en", lambda g: g["terms"]["octave"].update(name="Perfect Octave"))
    assert find_glossary_problems(clash) == [
        "glossary [en]: 'perfect octave' is a form of both interval:P8 and term:octave"
    ]


# ------------------------------------------------------------------------- the token


def test_a_term_token_is_a_kind_and_a_slug() -> None:
    assert validate_token("term:treble-clef") == "term:treble-clef"
    assert find_tokens("The {{term:sharp}} and the {{ term:double-flat }}.") == [
        "term:sharp",
        "term:double-flat",
    ]
    for bad in ("term:", "term:Treble", "term:-clef", "term:clef-", "term:a--b", "term:f#"):
        with pytest.raises(MusicError):
            validate_token(bad)


def test_a_token_must_name_a_term_every_glossary_has(bundle: ContentBundle) -> None:
    texts = {"en": {"a": "See {{term:sharp}} and {{term:nonsense}}."}}
    assert find_token_problems("lesson:x", texts, bundle.glossaries) == [
        f"lesson:x [en] a: glossary [{locale}] has no term nonsense"
        for locale in ("en", "ru", "zh")
    ]
    only_ru = changed(bundle, "ru", lambda g: g["terms"].pop("tempo"))
    assert find_token_problems("lesson:x", {"en": {"a": "{{term:tempo}}"}}, only_ru) == [
        "lesson:x [en] a: glossary [ru] has no term tempo"
    ]


def test_the_validator_reports_an_unknown_term_in_content(
    settings: Settings, tmp_path: Path
) -> None:
    root = tmp_path / "content"
    shutil.copytree(settings.content_dir, root)
    path = root / LESSON / "i18n/en.json"
    texts = json.loads(path.read_text("utf-8"))
    texts["staff.intro"] += " {{term:staff}} {{term:hemidemisemiquaver}}"
    path.write_text(json.dumps(texts, ensure_ascii=False), "utf-8")
    problems = validate_bundle(FsContentRepository(root).load())
    assert problems and all("has no term hemidemisemiquaver" in problem for problem in problems)


# --------------------------------------------------------------------------- the API


@pytest.mark.db
async def test_the_glossary_is_served_with_definitions_and_forms(
    client: httpx.AsyncClient, auth: dict[str, str]
) -> None:
    russian = (await client.get(f"{API}/content/glossary", params={"lang": "ru"})).json()
    sharp = russian["terms"]["sharp"]
    assert sharp["name"] == "диез" and sharp["short"] == "♯" and sharp["category"] == "accidentals"
    assert "полутон" in sharp["definition"] and "диеза" in sharp["forms"]
    assert russian["intervals"]["m3"]["forms"] == ["мал* терци*"]
    assert russian["intervals"]["m3"]["definition"].startswith("Три полутона")
    english = (await client.get(f"{API}/content/glossary", params={"lang": "en"})).json()
    assert english["terms"]["treble-clef"]["name"] == "treble clef"
    assert set(english["terms"]) == set(russian["terms"])


# ------------------------------------------------- an installation that already runs


async def store_old_glossaries(database: Database, bundle: ContentBundle) -> None:
    """What an installation of the previous release has: glossaries without terms."""
    old = copy.deepcopy(glossary_documents(bundle.documents))
    for body in old.values():
        del body["terms"]
    async with database.session_factory() as session, session.begin():
        await write_glossaries(session, old)


@pytest.mark.db
async def test_new_glossaries_reach_a_running_installation_by_command(
    app: FastAPI, client: httpx.AsyncClient, settings: Settings, bundle: ContentBundle
) -> None:
    database: Database = app.state.db
    await store_old_glossaries(database, bundle)
    await app.state.glossaries.refresh()
    before = (await client.get(f"{API}/content/glossary", params={"lang": "en"})).json()
    assert before["terms"] == {}

    assert await import_glossaries(settings, settings.content_dir) == 3
    await app.state.glossaries.refresh()
    after = (await client.get(f"{API}/content/glossary", params={"lang": "en"})).json()
    assert "sharp" in after["terms"]
    async with database.session_factory() as session:
        assert await read_glossaries(session) == glossary_documents(bundle.documents)
        # The course was left alone.
        course = await get_course(session, COURSE)
        assert course is not None and course.version == 1


@pytest.mark.db
async def test_starting_up_does_not_replace_stored_glossaries_but_says_so(
    app: FastAPI,
    client: httpx.AsyncClient,
    bundle: ContentBundle,
    caplog: pytest.LogCaptureFixture,
) -> None:
    database: Database = app.state.db
    with caplog.at_level(logging.WARNING, logger="app.content.seed"):
        await seed_content(database.session_factory, bundle.documents, OFFICIAL_USER_ID)
    assert caplog.records == []  # the same as the release's: nothing to say

    await store_old_glossaries(database, bundle)
    with caplog.at_level(logging.WARNING, logger="app.content.seed"):
        await seed_content(database.session_factory, bundle.documents, OFFICIAL_USER_ID)
    assert "scripts.content_sync glossary" in caplog.text
    async with database.session_factory() as session:
        # Replicas of the previous release may still be reading them.
        assert all("terms" not in body for body in (await read_glossaries(session)).values())


@pytest.mark.db
async def test_glossaries_that_would_break_stored_texts_are_refused(
    app: FastAPI,
    client: httpx.AsyncClient,
    settings: Settings,
    bundle: ContentBundle,
    tmp_path: Path,
) -> None:
    database: Database = app.state.db
    # Somebody's lesson refers to a term...
    path = f"{LESSON}/i18n/en.json"
    texts = {**bundle.documents[path], "staff.intro": "The {{term:tempo}} of a piece."}
    async with database.session_factory() as session, session.begin():
        course = await get_course(session, COURSE, lock=True)
        assert course is not None
        await write_course_documents(session, course, {path: texts}, None)
    # ...which the new glossaries drop, in every language.
    root = tmp_path / "content"
    shutil.copytree(settings.content_dir, root)
    for locale in ("en", "ru", "zh"):
        file = root / "glossary" / f"{locale}.json"
        body = json.loads(file.read_text("utf-8"))
        del body["terms"]["tempo"]
        file.write_text(json.dumps(body, ensure_ascii=False), "utf-8")

    with pytest.raises(ContentError) as refused:
        await import_glossaries(settings, root)
    assert refused.value.problems == [
        f"lesson:{COURSE}/notes-on-the-staff [en] staff.intro: "
        f"glossary [{locale}] has no term tempo"
        for locale in ("en", "ru", "zh")
    ]
    async with database.session_factory() as session:
        assert await read_glossaries(session) == glossary_documents(bundle.documents)


@pytest.mark.db
async def test_incomplete_glossaries_are_refused(
    app: FastAPI, client: httpx.AsyncClient, settings: Settings, tmp_path: Path
) -> None:
    root = tmp_path / "content"
    shutil.copytree(settings.content_dir, root)
    file = root / "glossary" / "zh.json"
    body = json.loads(file.read_text("utf-8"))
    del body["terms"]["flat"]
    file.write_text(json.dumps(body, ensure_ascii=False), "utf-8")
    with pytest.raises(ContentError, match="terms lacks flat"):
        await import_glossaries(settings, root)
