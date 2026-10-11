"""The articles a new installation starts with.

They are files of the release: `content/help/<audience>/<NN>-<slug>/<locale>.md`,
where NN orders the articles and the first line of a file, `# Title`, is its
title. At start-up every article the database does not have yet is stored. One
that is already there is never touched, whatever the file says now: from then
on it is edited in the application, and those edits are what counts.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.help.models import AUDIENCES, HelpArticle

logger = logging.getLogger(__name__)

# Arbitrary constant identifying the advisory lock that serialises seeding.
_SEED_LOCK = 0x464D4C_03
_DIRECTORY = re.compile(r"^(?P<position>\d+)-(?P<slug>[a-z0-9]+(?:-[a-z0-9]+)*)$")
_FILE = re.compile(r"^(?P<locale>[a-z]{2})\.md$")


class HelpFileError(ValueError):
    """A file of the release that cannot be an article."""


@dataclass(frozen=True, slots=True)
class SeedArticle:
    slug: str
    locale: str
    audience: str
    position: int
    title: str
    body: str


def parse_article(text: str, where: str) -> tuple[str, str]:
    """The title and the body of an article file: `# Title`, a blank line, Markdown."""
    first, _, rest = text.lstrip("\ufeff").partition("\n")
    title = first.removeprefix("# ").strip()
    if not first.startswith("# ") or not title:
        raise HelpFileError(f"{where}: the first line must be `# Title`")
    body = rest.strip()
    if not body:
        raise HelpFileError(f"{where}: the article has no text")
    return title, body + "\n"


def read_help_files(root: Path) -> list[SeedArticle]:
    """Every article under `root`. A missing directory is an installation without any."""
    articles: list[SeedArticle] = []
    slugs: dict[str, str] = {}
    for audience in AUDIENCES:
        for directory in sorted(path for path in (root / audience).glob("*") if path.is_dir()):
            where = f"help/{audience}/{directory.name}"
            named = _DIRECTORY.match(directory.name)
            if named is None:
                raise HelpFileError(f"{where}: name the directory <number>-<slug>")
            slug = named["slug"]
            if slugs.setdefault(slug, where) != where:
                raise HelpFileError(f"{where}: the slug is already used by {slugs[slug]}")
            for file in sorted(directory.iterdir()):
                match = _FILE.match(file.name)
                if match is None:
                    raise HelpFileError(f"{where}/{file.name}: name the file <language>.md")
                title, body = parse_article(file.read_text("utf-8"), f"{where}/{file.name}")
                articles.append(
                    SeedArticle(
                        slug=slug,
                        locale=match["locale"],
                        audience=audience,
                        position=int(named["position"]),
                        title=title,
                        body=body,
                    )
                )
    return articles


async def seed_help(
    session_factory: async_sessionmaker[AsyncSession], articles: list[SeedArticle]
) -> int:
    """Store the articles the database lacks; returns how many were added.

    Safe to call from every replica at start-up: an advisory lock lets one of them
    seed while the others wait, and a row that exists is left as it is.
    """
    if not articles:
        return 0
    async with session_factory() as session, session.begin():
        await session.execute(select(func.pg_advisory_xact_lock(_SEED_LOCK)))
        # An article follows the audience and position it already has in the database.
        placed = {
            slug: (audience, position)
            for slug, audience, position in await session.execute(
                select(HelpArticle.slug, HelpArticle.audience, HelpArticle.position).distinct()
            )
        }
        added = 0
        for article in articles:
            audience, position = placed.get(article.slug, (article.audience, article.position))
            result = await session.execute(
                insert(HelpArticle)
                .values(
                    slug=article.slug,
                    locale=article.locale,
                    audience=audience,
                    position=position,
                    title=article.title,
                    body=article.body,
                    version=1,
                )
                .on_conflict_do_nothing()
                .returning(HelpArticle.slug)
            )
            added += len(result.all())
    if added:
        logger.info("stored %d help article(s) from the release", added)
    return added
