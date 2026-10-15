"""a sixth role: guest

Public lessons can be tried without an account. Whoever does it gets a guest: an
account row that only owns attempts and progress, so that they can move into a real
account at sign-in (auth/guests.py). It has no address and no password anybody knows.

Only the list of roles the database accepts changes. The release before this one never
writes the new role, so it runs on this schema unchanged.

Revision ID: 0017
Revises: 0016
Create Date: 2026-10-15 10:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BEFORE = "role IN ('student', 'teacher', 'admin', 'developer', 'root')"
AFTER = "role IN ('student', 'teacher', 'admin', 'developer', 'root', 'guest')"


def upgrade() -> None:
    op.drop_constraint(op.f("ck_users_known_role"), "users", type_="check")
    op.create_check_constraint(op.f("ck_users_known_role"), "users", AFTER)


def downgrade() -> None:
    """Guests go, with their attempts and progress (the foreign keys cascade): the
    release before has no way to show them, and nobody can sign in as one."""
    op.execute("DELETE FROM users WHERE role = 'guest'")
    op.drop_constraint(op.f("ck_users_known_role"), "users", type_="check")
    op.create_check_constraint(op.f("ck_users_known_role"), "users", BEFORE)
