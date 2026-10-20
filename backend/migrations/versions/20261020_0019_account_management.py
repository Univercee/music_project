"""account management: the journal, new passwords by mail, slow wrong passwords, a second factor

Additive: one new table and new columns, each with a default the database fills in.
The previous release does not know them: the rows it writes get the defaults (a link
for confirming the address, no wrong passwords, no second factor), and nothing it does
reads them.

Revision ID: 0019
Revises: 0018
Create Date: 2026-10-20 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("actor_email", sa.String(length=320), nullable=True),
        sa.Column("action", sa.String(length=48), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=True),
        sa.Column("target_email", sa.String(length=320), nullable=True),
        sa.Column("details", JSON, nullable=False),
        sa.Column("ip", sa.String(length=45), nullable=True),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_audit_events_actor_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["target_id"],
            ["users.id"],
            name=op.f("fk_audit_events_target_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_events")),
    )
    op.create_index(op.f("ix_audit_events_at"), "audit_events", ["at"])
    op.create_index(op.f("ix_audit_events_target_id"), "audit_events", ["target_id"])

    op.add_column(
        "email_verifications",
        sa.Column("purpose", sa.String(length=16), server_default="verify", nullable=False),
    )
    op.add_column(
        "users", sa.Column("failed_logins", sa.Integer(), server_default="0", nullable=False)
    )
    op.add_column("users", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("totp_secret", sa.String(length=255), nullable=True))
    op.add_column(
        "users", sa.Column("totp_enabled_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("users", sa.Column("totp_last_step", sa.BigInteger(), nullable=True))
    op.add_column("users", sa.Column("last_sign_in_ip", sa.String(length=45), nullable=True))
    op.add_column(
        "users",
        sa.Column("totp_recovery", JSON, server_default=sa.text("'[]'"), nullable=False),
    )


def downgrade() -> None:
    for column in (
        "totp_recovery",
        "last_sign_in_ip",
        "totp_last_step",
        "totp_enabled_at",
        "totp_secret",
        "locked_until",
        "failed_logins",
    ):
        op.drop_column("users", column)
    op.drop_column("email_verifications", "purpose")
    op.drop_table("audit_events")
