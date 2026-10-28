"""What search engines read (robots.txt, sitemap.xml), what the gateway puts into pages (the
fragments), and the settings of the page "SEO" (`seo.manage`).

The gateway serves /robots.txt and /sitemap.xml of each host from here and asks for the
fragments of every page it serves, naming the page in X-Original-URI (docs/seo.md).
Everything but the settings is public: it says nothing that a public page does not.
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Query, Request, Response

from app.auth.deps import client_address, require_permission
from app.auth.models import User
from app.auth.permissions import MANAGE_SEO
from app.core.db import SessionDep
from app.seo import fragments
from app.seo.hosts import place_of
from app.seo.pages import Asked, PageFinder
from app.seo.robots import robots, sitemap
from app.seo.schemas import SeoSettingsIn, SeoSettingsOut
from app.seo.service import SeoDep

router = APIRouter(prefix="/seo", tags=["seo"])

SeoManager = Annotated[User, Depends(require_permission(MANAGE_SEO))]
# What a search engine may keep: a few minutes, so that a change is seen soon.
_FOR_ENGINES = "public, max-age=300"


def _host(request: Request) -> str | None:
    # The gateway passes on the host people asked for (Host $http_host).
    return request.headers.get("host")


@router.get("/robots.txt", response_class=Response)
async def get_robots(request: Request, service: SeoDep) -> Response:
    """robots.txt of the host asked: everything closed where nothing is for search engines."""
    place = place_of(_host(request), request.app.state.settings)
    text = robots(place, indexing=await service.indexing())
    return Response(text, media_type="text/plain", headers={"Cache-Control": _FOR_ENGINES})


@router.get("/sitemap.xml", response_class=Response)
async def get_sitemap(request: Request, session: SessionDep, service: SeoDep) -> Response:
    """The public pages of the host asked, in each of their languages. 404 where nothing
    may be indexed."""
    place = place_of(_host(request), request.app.state.settings)
    if not (place.for_search and await service.indexing()):
        return Response("not found\n", status_code=404, media_type="text/plain")
    text = await sitemap(session, place)
    return Response(text, media_type="application/xml", headers={"Cache-Control": _FOR_ENGINES})


@router.get("/fragment/{kind}", response_class=Response)
async def get_fragment(
    request: Request,
    kind: Literal["meta", "head", "body"],
    session: SessionDep,
    service: SeoDep,
    original_uri: Annotated[str | None, Header(alias="X-Original-URI")] = None,
    path: Annotated[
        str | None, Query(max_length=2048, description="The page, when no gateway names it")
    ] = None,
) -> Response:
    """A part of the HTML of a page, for the gateway to put into it."""
    settings = request.app.state.settings
    place = place_of(_host(request), settings)
    seo = await service.current()
    finder = PageFinder(
        session, settings, request.app.state.content_cache, request.app.state.glossaries
    )
    page = await finder.find(place, Asked.of(original_uri or path or "/"), seo)
    if kind == "meta":
        html = fragments.meta(page)
    elif kind == "head":
        html = fragments.head(page, place, seo, indexing=await service.indexing())
    else:
        html = fragments.body(page)
    # Asked anew for every page: what it shows can change at any moment.
    return Response(html, media_type="text/html", headers={"Cache-Control": "no-store"})


@router.get("/settings", response_model=SeoSettingsOut)
async def get_seo_settings(_: SeoManager, service: SeoDep) -> SeoSettingsOut:
    return await service.read()


@router.put("/settings", response_model=SeoSettingsOut)
async def save_seo_settings(
    request: Request, data: SeoSettingsIn, manager: SeoManager, service: SeoDep
) -> SeoSettingsOut:
    """Change the settings; written to the journal of account management (audit_events)."""
    return await service.save(manager, data, client_address(request))
