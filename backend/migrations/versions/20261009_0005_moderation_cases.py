"""moderation cases

Additive: a table for cases, and a place on courses and lessons for what the
moderator wrote when blocking them. The previous release ignores both.

Revision ID: 0005
Revises: 0004
Create Date: 2026-10-09 20:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "moderation_cases",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("target_kind", sa.String(length=16), nullable=False),
        sa.Column("target_id", sa.String(length=64), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("submitted_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decision", sa.String(length=16), nullable=True),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "target_kind IN ('user', 'course', 'lesson')",
            name=op.f("ck_moderation_cases_known_target_kind"),
        ),
        sa.CheckConstraint(
            "status IN ('open', 'resolved')", name=op.f("ck_moderation_cases_known_status")
        ),
        sa.CheckConstraint(
            "decision IS NULL OR decision IN ('block', 'dismiss', 'lift')",
            name=op.f("ck_moderation_cases_known_decision"),
        ),
        sa.CheckConstraint(
            "(status = 'open') = (decision IS NULL)",
            name=op.f("ck_moderation_cases_open_means_undecided"),
        ),
        sa.ForeignKeyConstraint(
            ["decided_by"],
            ["users.id"],
            name=op.f("fk_moderation_cases_decided_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by"],
            ["users.id"],
            name=op.f("fk_moderation_cases_submitted_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_moderation_cases")),
    )
    # At most one undecided case per target, guaranteed by the database.
    op.create_index(
        "uq_moderation_cases_one_open",
        "moderation_cases",
        ["target_kind", "target_id"],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
    )
    op.create_index(
        "ix_moderation_cases_status_created",
        "moderation_cases",
        ["status", "created_at"],
        unique=False,
    )
    op.add_column("courses", sa.Column("moderation_note", sa.String(length=2000), nullable=True))
    op.add_column("lessons", sa.Column("moderation_note", sa.String(length=2000), nullable=True))


def downgrade() -> None:
    op.drop_column("lessons", "moderation_note")
    op.drop_column("courses", "moderation_note")
    op.drop_index("ix_moderation_cases_status_created", table_name="moderation_cases")
    op.drop_index(
        "uq_moderation_cases_one_open",
        table_name="moderation_cases",
        postgresql_where=sa.text("status = 'open'"),
    )
    op.drop_table("moderation_cases")
