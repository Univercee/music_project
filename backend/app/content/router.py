"""Read-only content API.

Responses depend only on the content version and the language, so they carry an
ETag and public cache headers: browsers revalidate cheaply and a CDN can serve them.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel

from app.content.models import Glossary
from app.content.schemas import CourseOut, LessonOut
from app.content.service import ContentDep, ContentService

router = APIRouter(prefix="/content", tags=["content"])

LangQuery = Annotated[
    str | None, Query(description="Content language; unknown values fall back to the default")
]
# Content can change at any moment (it is edited in the running application), so
# caches must ask before reuse. Asking is cheap: an unchanged version answers 304.
_CACHE_CONTROL = "public, no-cache"


def _cached(request: Request, content: ContentService, locale: str, payload: BaseModel) -> Response:
    etag = f'"{content.version}-{locale}"'
    headers = {"ETag": etag, "Cache-Control": _CACHE_CONTROL, "Vary": "Accept-Encoding"}
    if etag in request.headers.get("if-none-match", ""):
        return Response(status_code=304, headers=headers)
    return Response(
        content=payload.model_dump_json(by_alias=True),
        media_type="application/json",
        headers=headers,
    )


@router.get("/course", response_model=CourseOut)
async def get_course(request: Request, content: ContentDep, lang: LangQuery = None) -> Response:
    """The course tree: topics and their lessons, in order."""
    locale = content.resolve_locale(lang)
    return _cached(request, content, locale, content.course_out(locale))


@router.get("/lessons/{lesson_id}", response_model=LessonOut)
async def get_lesson(
    request: Request, lesson_id: str, content: ContentDep, lang: LangQuery = None
) -> Response:
    """A lesson's theory. Exercises are not included; they come from the attempts API."""
    locale = content.resolve_locale(lang)
    return _cached(request, content, locale, content.lesson_out(lesson_id, locale))


@router.get("/glossary", response_model=Glossary)
async def get_glossary(request: Request, content: ContentDep, lang: LangQuery = None) -> Response:
    """Musical terminology of a language, used by the client to render music tokens."""
    locale = content.resolve_locale(lang)
    return _cached(request, content, locale, content.glossary(locale))
