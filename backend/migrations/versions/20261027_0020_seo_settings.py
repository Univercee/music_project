"""seo: the settings of the page "SEO"

Additive: one new table. The previous release does not know it and reads nothing from it;
without a row the application uses the defaults.

Revision ID: 0020
Revises: 0019
Create Date: 2026-10-27 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "seo_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("indexing_enabled", sa.Boolean(), nullable=False),
        sa.Column("yandex_metrika_id", sa.BigInteger(), nullable=True),
        sa.Column("webvisor", sa.Boolean(), nullable=False),
        sa.Column("yandex_verification", sa.String(length=128), nullable=True),
        sa.Column("google_verification", sa.String(length=128), nullable=True),
        sa.Column("landing_meta", JSON, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint("id = 1", name=op.f("ck_seo_settings_one_row")),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name=op.f("fk_seo_settings_updated_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_seo_settings")),
    )


def downgrade() -> None:
    op.drop_table("seo_settings")
