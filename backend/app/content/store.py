"""Documents that belong to the installation rather than to a course: the glossaries.

Musical terminology is shared by every course and lesson, so it is stored once,
as documents addressed by path ("glossary/<locale>.json"). `content_meta.revision`
grows with every change to them, which is how a replica notices that its loaded
copy is out of date. Courses and lessons are rows of their own (catalog_store.py).

The table also still holds the course documents of the release before the catalog
existed. They were copied into the catalog by a migration and are no longer read.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, BigInteger, ForeignKey, SmallInteger, String, delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.content.repository import Documents
from app.core.db import Base, utcnow

_META_ID = 1
GLOSSARY_PREFIX = "glossary/"


class ContentDocument(Base):
    __tablename__ = "content_documents"

    # Same paths as in the content directory, e.g. "glossary/ru.json".
    path: Mapped[str] = mapped_column(String(300), primary_key=True)
    # `json`, not `jsonb`: it keeps the key order authors wrote, so an export diffs cleanly.
    body: Mapped[dict[str, Any]] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )


class ContentMeta(Base):
    """One row. Its revision counts changes to the shared documents."""

    __tablename__ = "content_meta"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, default=_META_ID)
    revision: Mapped[int] = mapped_column(BigInteger, default=0)


def glossary_documents(documents: Documents) -> Documents:
    """The glossaries among a set of documents, e.g. those of a content directory."""
    return {path: body for path, body in documents.items() if path.startswith(GLOSSARY_PREFIX)}


async def current_revision(session: AsyncSession) -> int | None:
    """The revision of the shared documents, or None if there are none yet."""
    return await session.scalar(select(ContentMeta.revision).where(ContentMeta.id == _META_ID))


async def read_glossaries(session: AsyncSession) -> Documents:
    rows = await session.execute(
        select(ContentDocument.path, ContentDocument.body).where(
            ContentDocument.path.startswith(GLOSSARY_PREFIX, autoescape=True)
        )
    )
    return dict(rows.all())


async def write_glossaries(
    session: AsyncSession, documents: Documents, user_id: uuid.UUID | None = None
) -> None:
    """Make the stored glossaries exactly these and bump the revision. The caller commits."""
    documents = glossary_documents(documents)
    now = utcnow()
    await session.execute(
        delete(ContentDocument).where(
            ContentDocument.path.startswith(GLOSSARY_PREFIX, autoescape=True),
            ContentDocument.path.notin_(list(documents)),
        )
    )
    for path, body in documents.items():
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
