"""seo: the front page's texts leave the settings

Contracting: release 0.30.0 reads and writes `seo_settings.landing_meta`, so this is applied
only when no replica of it is left (docs/operations.md, "Обновление в два шага"). The
front page's title and description are in its own code (site/i18n).

Revision ID: 0021
Revises: 0020
Create Date: 2026-10-28 14:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.drop_column("seo_settings", "landing_meta")


def downgrade() -> None:
    op.add_column(
        "seo_settings",
        sa.Column("landing_meta", JSON, nullable=False, server_default=sa.text("'{}'")),
    )
