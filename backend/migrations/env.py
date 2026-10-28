"""Alembic environment. Migrations run as a separate one-off job, never at app start,
so several replicas starting at once cannot race on the schema."""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection, pool
from sqlalchemy.ext.asyncio import create_async_engine

from app.attempts import models as _attempts  # noqa: F401 - registers tables on Base.metadata
from app.auth import audit as _audit  # noqa: F401
from app.auth import models as _auth  # noqa: F401
from app.content import catalog_store as _catalog  # noqa: F401
from app.content import grants as _grants  # noqa: F401
from app.content import store as _content  # noqa: F401
from app.core.config import get_settings
from app.core.db import Base
from app.feedback import models as _feedback  # noqa: F401
from app.help import models as _help  # noqa: F401
from app.moderation import models as _moderation  # noqa: F401
from app.progress import models as _progress  # noqa: F401
from app.seo import models as _seo  # noqa: F401
from app.submissions import models as _submissions  # noqa: F401
from app.teaching import models as _teaching  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=get_settings().database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def _run(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    engine = create_async_engine(get_settings().database_url, poolclass=pool.NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(_run)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
