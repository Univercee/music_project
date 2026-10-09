"""Content documents in PostgreSQL: what the running application serves and edits.

The database is the single source of truth at runtime. It is seeded once from the
`content/` directory of the release; after that, changes come from the editor and
are seen by every replica. `content_meta.revision` grows with every change, which
is how a replica notices that its loaded copy is out of date.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, BigInteger, ForeignKey, SmallInteger, String, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from app.content.repository import Documents
from app.core.db import Base, utcnow

# Arbitrary constant identifying the advisory lock that serialises seeding.
_SEED_LOCK = 0x464D4C_02
_META_ID = 1


class ContentDocument(Base):
    __tablename__ = "content_documents"

    # Same paths as in the content directory, e.g. "topics/<id>/topic.json".
    path: Mapped[str] = mapped_column(String(300), primary_key=True)
    # `json`, not `jsonb`: it keeps the key order authors wrote, so an export diffs cleanly.
    body: Mapped[dict[str, Any]] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )


class ContentMeta(Base):
    """One row. Its revision counts changes; locking it serialises writers."""

    __tablename__ = "content_meta"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, default=_META_ID)
    revision: Mapped[int] = mapped_column(BigInteger, default=0)


async def current_revision(session: AsyncSession) -> int | None:
    """The content revision, or None if the database has not been seeded."""
    return await session.scalar(select(ContentMeta.revision).where(ContentMeta.id == _META_ID))


async def read_documents(session: AsyncSession) -> Documents:
    rows = await session.execute(select(ContentDocument.path, ContentDocument.body))
    return dict(rows.all())


async def lock_for_write(session: AsyncSession) -> int:
    """Take the content write lock for the rest of the transaction; returns the revision.

    Two editors saving at once, on any replicas, are processed one after the other,
    so each validates against what the other has already committed.
    """
    revision = await session.scalar(
        select(ContentMeta.revision).where(ContentMeta.id == _META_ID).with_for_update()
    )
    if revision is None:
        raise RuntimeError("content has not been seeded")
    return revision


async def write_documents(
    session: AsyncSession, changes: dict[str, Any | None], user_id: uuid.UUID | None
) -> None:
    """Upsert the changed documents (None deletes) and bump the revision. The caller commits."""
    now = utcnow()
    removed = [path for path, body in changes.items() if body is None]
    if removed:
        await session.execute(delete(ContentDocument).where(ContentDocument.path.in_(removed)))
    for path, body in changes.items():
        if body is None:
            continue
        statement = insert(ContentDocument).values(
            path=path, body=body, updated_at=now, updated_by=user_id
        )
        await session.execute(
            statement.on_conflict_do_update(
                index_elements=[ContentDocument.path],
                set_={"body": body, "updated_at": now, "updated_by": user_id},
            )
        )
    statement = insert(ContentMeta).values(id=_META_ID, revision=1)
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=[ContentMeta.id], set_={"revision": ContentMeta.revision + 1}
        )
    )


async def replace_documents(session: AsyncSession, documents: Documents) -> None:
    """Make the stored content exactly `documents`. The caller commits."""
    existing = await read_documents(session)
    changes: dict[str, Any | None] = dict.fromkeys(existing.keys() - documents.keys())
    changes.update(documents)
    await write_documents(session, changes, None)


async def seed_if_empty(
    session_factory: async_sessionmaker[AsyncSession], documents: Documents
) -> bool:
    """Store the seed documents unless content is already there. True if it seeded.

    Safe to call from every replica at start-up: an advisory lock lets one of them
    seed while the others wait and then find the work done.
    """
    async with session_factory() as session, session.begin():
        await session.execute(select(func.pg_advisory_xact_lock(_SEED_LOCK)))
        if await current_revision(session) is not None:
            return False
        await write_documents(session, dict(documents), None)
        return True
