"""admin role and content store

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-06 21:50:36.649489
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "content_meta",
        sa.Column("id", sa.SmallInteger(), nullable=False),
        sa.Column("revision", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_content_meta")),
    )
    op.create_table(
        "content_documents",
        sa.Column("path", sa.String(length=300), nullable=False),
        sa.Column("body", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name=op.f("fk_content_documents_updated_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("path", name=op.f("pk_content_documents")),
    )
    op.add_column(
        "users",
        sa.Column("role", sa.String(length=16), server_default="user", nullable=False),
    )
    op.add_column(
        "attempts",
        sa.Column(
            "texts",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
    )
    # An installation with exactly one account: that account is its administrator.
    # With no accounts, the first person to register becomes one (see AuthService.register).
    # With several, nobody is promoted; use `python -m scripts.set_role`.
    op.execute("UPDATE users SET role = 'admin' WHERE (SELECT count(*) FROM users) = 1")


def downgrade() -> None:
    op.drop_column("attempts", "texts")
    op.drop_column("users", "role")
    op.drop_table("content_documents")
    op.drop_table("content_meta")
