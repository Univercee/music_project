"""What each process keeps loaded, and how it stays in step with the database.

Parsing content on every request would be wasteful, so a process keeps loaded
copies. Two kinds of things are kept:

- the glossaries, shared by everything. The process looks for a newer revision
  of them at most once per `refresh_seconds`;
- courses and standalone lessons, most recently used first. Each is stored with
  the version of its row; a request reads that version (one small query, which
  it needs anyway to decide access) and reuses the copy only if it matches. A
  change saved through any replica is therefore seen on every replica at once.
"""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from app.content.models import Glossary
from app.content.repository import ContentError, Documents
from app.content.store import GLOSSARY_PREFIX, current_revision, read_glossaries
from app.core import metrics
from app.core.db import Database


@dataclass(frozen=True, slots=True)
class Glossaries:
    """The musical terminology of every language the installation has."""

    revision: int
    # As stored, by path: what a course is loaded together with.
    documents: Documents
    by_locale: dict[str, Glossary]

    @property
    def locales(self) -> tuple[str, ...]:
        return tuple(self.by_locale)


def parse_glossaries(revision: int, documents: Documents) -> Glossaries:
    by_locale: dict[str, Glossary] = {}
    for path, body in sorted(documents.items()):
        locale = path.removeprefix(GLOSSARY_PREFIX).removesuffix(".json")
        try:
            by_locale[locale] = Glossary.model_validate(body)
        except ValidationError as exc:
            raise ContentError(f"{path}: {exc.errors()[0]['msg']}") from exc
    return Glossaries(revision=revision, documents=documents, by_locale=by_locale)


class GlossaryProvider:
    """Hands out the current glossaries, reloading them when they have changed."""

    def __init__(self, database: Database, refresh_seconds: float) -> None:
        self._database = database
        self._refresh_seconds = refresh_seconds
        self._glossaries: Glossaries | None = None
        self._checked_at = float("-inf")
        self._lock = asyncio.Lock()

    async def get(self, *, fresh: bool = False) -> Glossaries:
        """The loaded glossaries. `fresh` checks the database first, whatever the interval."""
        due = time.monotonic() - self._checked_at >= self._refresh_seconds
        if fresh or due or self._glossaries is None:
            await self._sync()
        assert self._glossaries is not None
        return self._glossaries

    async def refresh(self) -> Glossaries:
        return await self.get(fresh=True)

    async def _sync(self) -> None:
        async with self._lock:  # one reload at a time, however many requests are waiting
            async with self._database.session_factory() as session:
                revision = await current_revision(session)
                if revision is None:
                    raise RuntimeError("the glossaries have not been seeded")
                if self._glossaries is None or revision != self._glossaries.revision:
                    self._glossaries = parse_glossaries(revision, await read_glossaries(session))
            self._checked_at = time.monotonic()


class ContentCache:
    """Loaded courses and lessons of this process, the least recently used dropped first."""

    def __init__(self, capacity: int = 64) -> None:
        self._capacity = capacity
        self._entries: OrderedDict[tuple[str, str], tuple[tuple[int, int], Any]] = OrderedDict()

    def get(self, kind: str, key: str, version: tuple[int, int]) -> Any | None:
        """The copy loaded from exactly this version, if there is one."""
        entry = self._entries.get((kind, key))
        if entry is None or entry[0] != version:
            metrics.CONTENT_CACHE.labels("miss").inc()
            return None
        metrics.CONTENT_CACHE.labels("hit").inc()
        self._entries.move_to_end((kind, key))
        return entry[1]

    def put(self, kind: str, key: str, version: tuple[int, int], value: Any) -> None:
        self._entries[(kind, key)] = (version, value)
        self._entries.move_to_end((kind, key))
        while len(self._entries) > self._capacity:
            self._entries.popitem(last=False)

    def __len__(self) -> int:
        return len(self._entries)
