"""a fifth role: developer

A developer reads what the installation says about itself (metrics, logs, errors,
the documentation, the component library) and nothing of the product: no studio, no
moderation, no accounts. The role is given from the server, like `admin`.

Only the list of roles the database accepts changes. The release before this one
knows four roles and never writes a fifth, so it runs on this schema unchanged.

Revision ID: 0016
Revises: 0015
Create Date: 2026-10-13 10:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BEFORE = "role IN ('student', 'teacher', 'admin', 'root')"
AFTER = "role IN ('student', 'teacher', 'admin', 'developer', 'root')"


def upgrade() -> None:
    op.drop_constraint(op.f("ck_users_known_role"), "users", type_="check")
    op.create_check_constraint(op.f("ck_users_known_role"), "users", AFTER)


def downgrade() -> None:
    """Developers become students: the release before has no interface for them, and a
    student's is the one that gives away nothing."""
    op.execute("UPDATE users SET role = 'student' WHERE role = 'developer'")
    op.drop_constraint(op.f("ck_users_known_role"), "users", type_="check")
    op.create_check_constraint(op.f("ck_users_known_role"), "users", BEFORE)
