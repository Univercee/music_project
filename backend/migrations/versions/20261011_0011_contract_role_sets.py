"""contract: drop the sets of roles

NOT compatible with the release in which an account had several roles: apply it
only once no replica of that release is running (docs/operations.md, "Обновление
в два шага"). It removes what 0010 kept alive for that release: the table
`user_roles` and the triggers that kept it in step with `users.role`.

Accounts that release changed while both ran already have their one role: the
trigger of 0010 set it from the rows as they were written.

Revision ID: 0011
Revises: 0010
Create Date: 2026-10-11 10:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("DROP TRIGGER easymusic_rows_for_new_account ON users")
    op.execute("DROP TRIGGER easymusic_role_to_rows ON users")
    op.drop_table("user_roles")  # its own trigger goes with it
    op.execute("DROP FUNCTION easymusic_rows_to_role()")
    op.execute("DROP FUNCTION easymusic_rows_for_new_account()")
    op.execute("DROP FUNCTION easymusic_role_to_rows()")
    op.execute("DROP FUNCTION easymusic_legacy_roles(text)")


def downgrade() -> None:
    """Bring the table back, filled from the roles, with the triggers of 0010."""
    from importlib import import_module

    expand = import_module("migrations.versions.20261011_0010_one_role_per_account")
    op.create_table(
        "user_roles",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.CheckConstraint(
            "role IN ('student', 'teacher', 'admin', 'root')", name=op.f("ck_user_roles_known_role")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_user_roles_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("user_id", "role", name=op.f("pk_user_roles")),
    )
    op.create_index(
        "uq_user_roles_single_root",
        "user_roles",
        ["role"],
        unique=True,
        postgresql_where=sa.text("role = 'root'"),
    )
    for statement in expand.FUNCTIONS:
        op.execute(statement)
    op.execute(
        "INSERT INTO user_roles (user_id, role) "
        "SELECT id, unnest(easymusic_legacy_roles(role)) FROM users"
    )
    for statement in expand.TRIGGERS:
        op.execute(statement)
