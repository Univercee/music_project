"""Read-only content API.

What a response holds depends only on the stored version of the content and the
language, so every response carries an ETag: a browser that has it asks again
cheaply and gets 304. Content can be private, so responses are marked `private`:
they are for the account that asked and must not be kept by a shared cache.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel

from app.auth.deps import CurrentUser
from app.auth.models import OFFICIAL_USER_ID
from app.content.access import can_edit, require_view
from app.content.hub import list_catalog, list_shared
from app.content.models import Glossary
from app.content.reader import ReaderDep
from app.content.schemas import (
    AuthorOut,
    CatalogItemOut,
    CatalogPageOut,
    CourseOut,
    LessonOut,
)
from app.core.db import SessionDep

router = APIRouter(tags=["content"])

LangQuery = Annotated[
    str | None, Query(description="Content language; unknown values fall back to the default")
]
# Content can change at any moment (it is edited in the running application), so
# caches must ask before reuse. Asking is cheap: an unchanged version answers 304.
_PRIVATE = "private, no-cache"
# The glossaries are the same for everyone, signed in or not.
_PUBLIC = "public, no-cache"


def _cached(request: Request, tag: str, payload: BaseModel, cache_control: str) -> Response:
    etag = f'"{tag}"'
    headers = {"ETag": etag, "Cache-Control": cache_control, "Vary": "Accept-Encoding"}
    if etag in request.headers.get("if-none-match", ""):
        return Response(status_code=304, headers=headers)
    return Response(
        content=payload.model_dump_json(by_alias=True),
        media_type="application/json",
        headers=headers,
    )


async def _course(
    request: Request, course_id: str, reader: ReaderDep, user: CurrentUser, lang: str | None
) -> Response:
    root = await reader.course_root(course_id)
    require_view(user.subject, root)
    content = await reader.course(root)
    locale = content.resolve_locale(lang or user.locale)
    mine = can_edit(user.subject, root)
    course = content.course_out(locale).model_copy(
        update={
            "author": AuthorOut(
                id=root.owner_id,
                name=await reader.owner_name(root.owner_id),
                official=root.owner_id == OFFICIAL_USER_ID,
            ),
            "visibility": root.visibility,
            "can_edit": mine,
        }
    )
    return _cached(
        request, f"{content.version}-{root.version}-{locale}-{int(mine)}", course, _PRIVATE
    )


@router.get("/content/courses/{course_id}", response_model=CourseOut)
async def get_course_by_id(
    request: Request, course_id: str, reader: ReaderDep, user: CurrentUser, lang: LangQuery = None
) -> Response:
    """A course: its topics and their lessons, in order."""
    return await _course(request, course_id, reader, user, lang)


@router.get("/content/lessons/{lesson_id}", response_model=LessonOut)
async def get_lesson(
    request: Request, lesson_id: str, reader: ReaderDep, user: CurrentUser, lang: LangQuery = None
) -> Response:
    """A lesson's theory. Exercises are not included; they come from the attempts API."""
    root = await reader.lesson_root(lesson_id)
    require_view(user.subject, root)
    content = await reader.load(root)
    locale = content.resolve_locale(lang or user.locale)
    mine = can_edit(user.subject, root)
    lesson = content.lesson_out(lesson_id, locale).model_copy(update={"can_edit": mine})
    return _cached(request, f"{content.version}-{locale}-{int(mine)}", lesson, _PRIVATE)


@router.get("/content/glossary", response_model=Glossary)
async def get_glossary(request: Request, reader: ReaderDep, lang: LangQuery = None) -> Response:
    """Musical terminology of a language, used by the client to render music tokens."""
    glossaries = await reader.glossaries()
    locales = glossaries.locales
    base = (lang or "").split("-")[0].lower()
    locale = lang if lang in locales else base if base in locales else None
    if locale is None:
        locale = "en" if "en" in locales else locales[0]
    return _cached(
        request, f"{glossaries.revision}-{locale}", glossaries.by_locale[locale], _PUBLIC
    )


@router.get("/catalog", response_model=CatalogPageOut)
async def get_catalog(
    session: SessionDep,
    user: CurrentUser,
    lang: LangQuery = None,
    q: Annotated[str | None, Query(max_length=100, description="Part of a title")] = None,
    cursor: Annotated[int, Query(ge=0, le=10_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=50)] = 24,
) -> CatalogPageOut:
    """The hub: public courses, one entry each, and public lessons that stand alone."""
    locale = (lang or user.locale or "en").split("-")[0].lower()
    return await list_catalog(
        session, locale=locale, query=(q or "").strip() or None, offset=cursor, limit=limit
    )


@router.get("/catalog/shared", response_model=list[CatalogItemOut])
async def get_shared_with_me(
    session: SessionDep, user: CurrentUser, lang: LangQuery = None
) -> list[CatalogItemOut]:
    """Private courses and lessons that their authors gave the asking account access to."""
    locale = (lang or user.locale or "en").split("-")[0].lower()
    return await list_shared(session, viewer_id=user.id, locale=locale)
