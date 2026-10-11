from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from app.core.schema import CamelModel

Audience = Literal["student", "teacher"]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
MAX_BODY = 50_000


class ArticleSummaryOut(CamelModel):
    """A line of the table of contents."""

    slug: str
    audience: Audience
    position: int
    title: str
    locale: str = Field(description="The language this title is in: the asked one, or a fallback")


class HelpIndexOut(CamelModel):
    articles: list[ArticleSummaryOut]
    can_edit: bool


class ArticleOut(CamelModel):
    slug: str
    audience: Audience
    position: int
    title: str
    body: str = Field(description="Markdown")
    locale: str
    locales: list[str] = Field(description="Every language the article is written in")
    version: int
    updated_at: datetime
    can_edit: bool


class ArticleIn(CamelModel):
    """An article in one language, as saved by an editor."""

    title: Title
    body: str = Field(min_length=1, max_length=MAX_BODY, description="Markdown")
    audience: Audience
    position: int = Field(default=0, ge=0, le=10_000)
    base_version: int | None = Field(
        default=None,
        description="The version the edit started from; null when this language is new",
    )
