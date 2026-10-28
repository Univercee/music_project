from __future__ import annotations

from datetime import datetime

from pydantic import Field, field_validator

from app.core.schema import CamelModel

# A verification code of a search engine: what goes into the content of its meta tag.
_CODE = r"^[A-Za-z0-9_-]{1,128}$"


class LandingMeta(CamelModel):
    """The title and the description of the front page in one language."""

    title: str = Field(default="", max_length=120)
    description: str = Field(default="", max_length=300)


class SeoSettingsIn(CamelModel):
    indexing_enabled: bool = Field(
        description="Whether search engines may index the site; the environment may forbid it"
    )
    yandex_metrika_id: int | None = Field(
        default=None, ge=1, le=10**12, description="The Yandex Metrika counter; null: none"
    )
    webvisor: bool = Field(default=False, description="Whether Metrika records sessions")
    yandex_verification: str | None = Field(default=None, pattern=_CODE)
    google_verification: str | None = Field(default=None, pattern=_CODE)
    landing_meta: dict[str, LandingMeta] = Field(
        default_factory=dict,
        description="The front page's title and description by language; empty: its own",
    )

    @field_validator("yandex_verification", "google_verification", mode="before")
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value


class SeoSettingsOut(SeoSettingsIn):
    indexing_allowed: bool = Field(
        description="Whether the environment lets this installation be indexed (APP_SEO_INDEXING)"
    )
    locales: list[str] = Field(description="The languages of the front page")
    updated_at: datetime | None
