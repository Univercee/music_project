"""Read-only content API.

Every response carries an ETag: a browser that has it asks again cheaply and gets
304. The tag is computed from the response itself, so it changes with anything the
response shows, not only with the content: the name of the author, who is asking,
whether the course is public. Content can be private, so responses are marked
`private`: they are for the account that asked and must not be kept by a shared cache.

Courses, lessons and the hub are read without an account too: then only what is
public is shown, the same as to any account that is neither its author nor given it.
"""

from __future__ import annotations

import hashlib
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel

from app.auth.deps import AccountUser, MaybeUser, subject_of
from app.auth.models import OFFICIAL_USER_ID
from app.content.access import can_edit, require_view
from app.content.address import (
    AuthorPart,
    CourseOrNone,
    SlugPart,
    course_address,
    lesson_address,
)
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


def _cached(request: Request, payload: BaseModel, cache_control: str) -> Response:
    body = payload.model_dump_json(by_alias=True)
    # Of the body, not of the versions it was built from: a tag put together by hand
    # leaves out whatever was forgotten (it left out the author's name), and the
    # browser then keeps showing what is no longer true.
    etag = f'"{hashlib.sha256(body.encode()).hexdigest()[:32]}"'
    headers = {"ETag": etag, "Cache-Control": cache_control, "Vary": "Accept-Encoding"}
    if etag in request.headers.get("if-none-match", ""):
        return Response(status_code=304, headers=headers)
    return Response(content=body, media_type="application/json", headers=headers)


@router.get("/content/{author}/{course}", response_model=CourseOut)
async def get_course(
    request: Request,
    author: AuthorPart,
    course: SlugPart,
    reader: ReaderDep,
    user: MaybeUser,
    lang: LangQuery = None,
) -> Response:
    """A course: its topics and their lessons, in order."""
    subject = subject_of(user)
    root = await reader.course_root(course_address(author, course))
    require_view(subject, root)
    content = await reader.course(root)
    locale = content.resolve_locale(lang or (user.locale if user else None))
    mine = can_edit(subject, root)
    name, handle = await reader.owner(root.owner_id)
    out = content.course_out(locale).model_copy(
        update={
            "author": AuthorOut(
                id=root.owner_id,
                name=name,
                handle=handle,
                official=root.owner_id == OFFICIAL_USER_ID,
            ),
            "visibility": root.visibility,
            "can_edit": mine,
        }
    )
    return _cached(request, out, _PRIVATE)


@router.get("/content/{author}/{course}/{lesson}", response_model=LessonOut)
async def get_lesson(
    request: Request,
    author: AuthorPart,
    course: CourseOrNone,
    lesson: SlugPart,
    reader: ReaderDep,
    user: MaybeUser,
    lang: LangQuery = None,
) -> Response:
    """A lesson's theory. Exercises are not included; they come from the attempts API.

    `course` is `-` for a lesson that stands alone.
    """
    lesson_id = lesson_address(author, course, lesson)
    subject = subject_of(user)
    root = await reader.lesson_root(lesson_id)
    require_view(subject, root)
    content = await reader.load(root)
    locale = content.resolve_locale(lang or (user.locale if user else None))
    mine = can_edit(subject, root)
    out = content.lesson_out(lesson_id, locale).model_copy(update={"can_edit": mine})
    return _cached(request, out, _PRIVATE)


@router.get("/content/glossary", response_model=Glossary)
async def get_glossary(request: Request, reader: ReaderDep, lang: LangQuery = None) -> Response:
    """Musical terminology of a language, used by the client to render music tokens."""
    glossaries = await reader.glossaries()
    locales = glossaries.locales
    base = (lang or "").split("-")[0].lower()
    locale = lang if lang in locales else base if base in locales else None
    if locale is None:
        locale = "en" if "en" in locales else locales[0]
    return _cached(request, glossaries.by_locale[locale], _PUBLIC)


@router.get("/catalog", response_model=CatalogPageOut)
async def get_catalog(
    session: SessionDep,
    user: MaybeUser,
    lang: LangQuery = None,
    q: Annotated[str | None, Query(max_length=100, description="Part of a title")] = None,
    cursor: Annotated[int, Query(ge=0, le=10_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=50)] = 24,
) -> CatalogPageOut:
    """The hub: public courses, one entry each, and public lessons that stand alone."""
    locale = (lang or (user.locale if user else None) or "en").split("-")[0].lower()
    return await list_catalog(
        session, locale=locale, query=(q or "").strip() or None, offset=cursor, limit=limit
    )


@router.get("/catalog/shared", response_model=list[CatalogItemOut])
async def get_shared_with_me(
    session: SessionDep, user: AccountUser, lang: LangQuery = None
) -> list[CatalogItemOut]:
    """Private courses and lessons that their authors gave the asking account access to."""
    locale = (lang or user.locale or "en").split("-")[0].lower()
    return await list_shared(session, viewer_id=user.id, locale=locale)
