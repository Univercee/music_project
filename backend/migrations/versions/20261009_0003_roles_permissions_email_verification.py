"""roles as a set, admin permissions, e-mail confirmation

Expand step: the previous release keeps working against this schema. It still
reads and writes users.role, and the accounts it creates count as confirmed
(the column default), as they always did for it.

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-09 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The author of the official course (app.auth.models.OFFICIAL_USER_ID). It gets
# its e-mail and password from the environment when the application starts.
OFFICIAL_USER_ID = "00000000-0000-4000-8000-00000000f1f1"


def upgrade() -> None:
    op.create_table(
        "user_roles",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.CheckConstraint(
            "role IN ('student', 'teacher', 'admin', 'root')",
            name=op.f("ck_user_roles_known_role"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_user_roles_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("user_id", "role", name=op.f("pk_user_roles")),
    )
    # At most one root, guaranteed by the database rather than by the application.
    op.create_index(
        "uq_user_roles_single_root",
        "user_roles",
        ["role"],
        unique=True,
        postgresql_where=sa.text("role = 'root'"),
    )
    op.create_table(
        "admin_permissions",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("permission", sa.String(length=64), nullable=False),
        sa.Column("granted_by", sa.Uuid(), nullable=True),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["granted_by"],
            ["users.id"],
            name=op.f("fk_admin_permissions_granted_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_admin_permissions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "permission", name=op.f("pk_admin_permissions")),
    )
    op.create_table(
        "email_verifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_email_verifications_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_email_verifications")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_email_verifications_token_hash")),
    )
    op.create_index(
        op.f("ix_email_verifications_user_id"), "email_verifications", ["user_id"], unique=False
    )

    # The default serves the previous release, which does not know the column: its
    # registrations stay usable. The new code writes NULL explicitly. Dropped in the
    # contract migration.
    op.add_column(
        "users",
        sa.Column(
            "email_verified_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=True,
        ),
    )
    op.add_column("users", sa.Column("disabled_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("blocked_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("blocked_reason", sa.String(length=500), nullable=True))

    # Accounts that exist were let in without confirmation and stay as they are.
    op.execute("UPDATE users SET email_verified_at = created_at")
    # Everyone was a learner; admins keep the role but hold no permissions: they may
    # hand things over for moderation, and root decides what more each may do.
    op.execute("INSERT INTO user_roles (user_id, role) SELECT id, 'student' FROM users")
    op.execute(
        "INSERT INTO user_roles (user_id, role) SELECT id, 'admin' FROM users WHERE role = 'admin'"
    )
    # The owner of the official course, without credentials for now.
    op.execute(
        "INSERT INTO users (id, email, password_hash, display_name, locale, role, settings, "
        "created_at, email_verified_at) VALUES "
        f"('{OFFICIAL_USER_ID}', 'official@system.invalid', '!', 'FiftyMinutesLearn', 'en', "
        "'user', '{}', now(), NULL)"
    )


def downgrade() -> None:
    op.execute(f"DELETE FROM users WHERE id = '{OFFICIAL_USER_ID}'")
    op.drop_column("users", "blocked_reason")
    op.drop_column("users", "blocked_at")
    op.drop_column("users", "disabled_at")
    op.drop_column("users", "email_verified_at")
    op.drop_index(op.f("ix_email_verifications_user_id"), table_name="email_verifications")
    op.drop_table("email_verifications")
    op.drop_table("admin_permissions")
    op.drop_index(
        "uq_user_roles_single_root",
        table_name="user_roles",
        postgresql_where=sa.text("role = 'root'"),
    )
    op.drop_table("user_roles")
