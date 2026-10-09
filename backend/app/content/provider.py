"""Keeps each process's loaded content in step with the database."""

from __future__ import annotations

import asyncio
import time

from app.content.repository import MemoryDocuments, load_bundle
from app.content.service import ContentService
from app.content.store import current_revision, read_documents
from app.core.db import Database


class ContentProvider:
    """Hands out the current `ContentService`, reloading it when content has changed.

    Content lives in the database, but parsing it on every request would be wasteful,
    so each process keeps a loaded copy. Before using it, the provider compares the
    stored revision with the one it loaded, at most once per `refresh_seconds`. A
    change saved through any replica is therefore visible on all of them within that
    interval, and immediately on the replica that saved it.
    """

    def __init__(self, database: Database, refresh_seconds: float) -> None:
        self._database = database
        self._refresh_seconds = refresh_seconds
        self._service: ContentService | None = None
        self._revision: int | None = None
        self._checked_at = float("-inf")
        self._lock = asyncio.Lock()

    @property
    def version(self) -> str | None:
        return self._service.version if self._service else None

    async def get(self, *, fresh: bool = False) -> ContentService:
        """The loaded content. `fresh` checks the database first, whatever the interval."""
        due = time.monotonic() - self._checked_at >= self._refresh_seconds
        if fresh or due or self._service is None:
            await self._sync(force=False)
        assert self._service is not None
        return self._service

    async def refresh(self) -> ContentService:
        """Reload now. Called by the replica that has just saved a change."""
        await self._sync(force=True)
        assert self._service is not None
        return self._service

    async def _sync(self, *, force: bool) -> None:
        async with self._lock:  # one reload at a time, however many requests are waiting
            async with self._database.session_factory() as session:
                revision = await current_revision(session)
                if revision is None:
                    raise RuntimeError("content has not been seeded")
                if force or self._service is None or revision != self._revision:
                    documents = await read_documents(session)
                    # Parsing and validating is CPU work; keep it off the event loop.
                    bundle = await asyncio.to_thread(load_bundle, MemoryDocuments(documents))
                    self._service = ContentService(bundle)
                    self._revision = revision
            self._checked_at = time.monotonic()
