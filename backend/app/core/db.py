"""Async SQLAlchemy engine and session wiring."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy import JSON, DateTime, MetaData
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core import metrics
from app.core.config import Settings

# JSONB on PostgreSQL; plain JSON elsewhere keeps the models portable.
JsonColumn = JSON().with_variant(JSONB(), "postgresql")


# Explicit constraint names keep migrations deterministic and reversible.
_NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=_NAMING_CONVENTION)
    type_annotation_map = {  # noqa: RUF012 - SQLAlchemy reads this as class configuration
        datetime: DateTime(timezone=True),
        dict[str, Any]: JsonColumn,
        list[Any]: JsonColumn,
    }


def utcnow() -> datetime:
    return datetime.now(UTC)


class Database:
    """Owns the engine. One instance per process, stored on `app.state`."""

    def __init__(self, settings: Settings) -> None:
        self.engine: AsyncEngine = create_async_engine(
            settings.database_url,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_pre_ping=True,
        )
        self.session_factory = async_sessionmaker(self.engine, expire_on_commit=False)
        self._stop_sampling = metrics.register_sampler(self._sample_pool)

    def _sample_pool(self) -> None:
        """How busy this process's pool is: what `easymusic_db_pool_connections` shows."""
        pool = self.engine.pool
        checked_out = getattr(pool, "checkedout", None)
        if checked_out is None:  # a pool without a size (tests may use one)
            return
        metrics.DB_POOL.labels("checked_out").set(pool.checkedout())  # type: ignore[attr-defined]
        metrics.DB_POOL.labels("idle").set(pool.checkedin())  # type: ignore[attr-defined]
        metrics.DB_POOL.labels("overflow").set(max(pool.overflow(), 0))  # type: ignore[attr-defined]

    async def dispose(self) -> None:
        self._stop_sampling()
        await self.engine.dispose()


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    database: Database = request.app.state.db
    async with database.session_factory() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]
