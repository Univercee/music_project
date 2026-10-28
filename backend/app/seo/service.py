"""The settings of the page "SEO": read on every page shown, changed now and then.

A page asks for its head and text from the gateway (fragments.py), so the settings are
read far more often than they change: each process keeps them for a while
(`seo_settings_ttl_seconds`). A change made through one process is seen by it at once and
by the others when their copy runs out.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.audit import record
from app.auth.models import User
from app.core.config import Settings
from app.core.db import SessionDep, utcnow
from app.core.errors import UnprocessableError
from app.seo.models import THE_ROW, SeoSettingsRow
from app.seo.schemas import LandingMeta, SeoSettingsIn, SeoSettingsOut
from app.seo.texts import SITE_LOCALES

SETTINGS_CHANGED = "seo.settings_changed"


@dataclass(frozen=True)
class SeoSettings:
    """The settings as the pages use them."""

    indexing_enabled: bool = True
    yandex_metrika_id: int | None = None
    webvisor: bool = False
    yandex_verification: str | None = None
    google_verification: str | None = None
    landing_meta: dict[str, LandingMeta] = field(default_factory=dict)
    updated_at: Any = None

    @classmethod
    def of(cls, row: SeoSettingsRow | None) -> SeoSettings:
        if row is None:
            return cls()
        return cls(
            indexing_enabled=row.indexing_enabled,
            yandex_metrika_id=row.yandex_metrika_id,
            webvisor=row.webvisor,
            yandex_verification=row.yandex_verification,
            google_verification=row.google_verification,
            landing_meta={
                locale: LandingMeta.model_validate(meta)
                for locale, meta in (row.landing_meta or {}).items()
            },
            updated_at=row.updated_at,
        )


class SeoSettingsCache:
    """A process's copy of the settings, read again when it is older than `ttl` seconds."""

    def __init__(self, ttl: float) -> None:
        self._ttl = ttl
        self._value: SeoSettings | None = None
        self._read_at = 0.0

    async def get(self, session: AsyncSession) -> SeoSettings:
        if self._value is None or time.monotonic() - self._read_at > self._ttl:
            row = await session.get(SeoSettingsRow, THE_ROW)
            self.put(SeoSettings.of(row))
        assert self._value is not None
        return self._value

    def put(self, value: SeoSettings) -> None:
        self._value = value
        self._read_at = time.monotonic()


class SeoService:
    def __init__(self, session: AsyncSession, settings: Settings, cache: SeoSettingsCache) -> None:
        self._session = session
        self._settings = settings
        self._cache = cache

    async def current(self) -> SeoSettings:
        return await self._cache.get(self._session)

    async def indexing(self) -> bool:
        """Whether search engines may index the installation now: the environment allows
        it and the page "SEO" has not closed it."""
        return self._settings.seo_indexing and (await self.current()).indexing_enabled

    async def read(self) -> SeoSettingsOut:
        return self._out(await self.current())

    async def save(self, actor: User, data: SeoSettingsIn, ip: str | None) -> SeoSettingsOut:
        unknown = sorted(set(data.landing_meta) - set(SITE_LOCALES))
        if unknown:
            raise UnprocessableError(
                "the front page has no such language",
                code="unknown_locale",
                details={"locales": unknown},
            )
        # A title alone would stand beside the page's own description, and the other way round.
        halves = sorted(
            locale
            for locale, meta in data.landing_meta.items()
            if bool(meta.title.strip()) != bool(meta.description.strip())
        )
        if halves:
            raise UnprocessableError(
                "the front page's title and description go together",
                code="landing_meta_incomplete",
                details={"locales": halves},
            )
        row = await self._session.get(SeoSettingsRow, THE_ROW, with_for_update=True)
        before = _snapshot(SeoSettings.of(row))
        if row is None:
            row = SeoSettingsRow(id=THE_ROW)
            self._session.add(row)
        row.indexing_enabled = data.indexing_enabled
        row.yandex_metrika_id = data.yandex_metrika_id
        row.webvisor = data.webvisor
        row.yandex_verification = data.yandex_verification
        row.google_verification = data.google_verification
        # Only what was written: an empty text means the page's own.
        row.landing_meta = {
            locale: meta.model_dump(by_alias=True)
            for locale, meta in sorted(data.landing_meta.items())
            if meta.title.strip() or meta.description.strip()
        }
        row.updated_at = utcnow()
        row.updated_by = actor.id
        value = SeoSettings.of(row)
        changed = {key for key, old in before.items() if _snapshot(value)[key] != old}
        if changed:
            record(
                self._session,
                SETTINGS_CHANGED,
                actor=actor,
                details={"changed": sorted(changed)},
                ip=ip,
            )
        await self._session.commit()
        self._cache.put(value)
        return self._out(value)

    def _out(self, value: SeoSettings) -> SeoSettingsOut:
        return SeoSettingsOut(
            indexing_enabled=value.indexing_enabled,
            yandex_metrika_id=value.yandex_metrika_id,
            webvisor=value.webvisor,
            yandex_verification=value.yandex_verification,
            google_verification=value.google_verification,
            landing_meta=value.landing_meta,
            indexing_allowed=self._settings.seo_indexing,
            locales=list(SITE_LOCALES),
            updated_at=value.updated_at,
        )


def _snapshot(value: SeoSettings) -> dict[str, Any]:
    """What a change is compared by: the names of the settings, not their values, go to
    the journal (a verification code is not a secret, but nobody needs it there)."""
    return {
        "indexingEnabled": value.indexing_enabled,
        "yandexMetrikaId": value.yandex_metrika_id,
        "webvisor": value.webvisor,
        "yandexVerification": value.yandex_verification,
        "googleVerification": value.google_verification,
        "landingMeta": {
            locale: meta.model_dump() for locale, meta in sorted(value.landing_meta.items())
        },
    }


def get_seo_cache(request: Request) -> SeoSettingsCache:
    cache: SeoSettingsCache = request.app.state.seo_cache
    return cache


def get_seo_service(
    request: Request,
    session: SessionDep,
    cache: Annotated[SeoSettingsCache, Depends(get_seo_cache)],
) -> SeoService:
    return SeoService(session, request.app.state.settings, cache)


SeoDep = Annotated[SeoService, Depends(get_seo_service)]
