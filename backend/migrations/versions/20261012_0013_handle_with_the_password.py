"""handles are chosen with the password, not at registration

An account now gets its handle when the link mailed to it is opened, together with
its password. Until then it has none, so `users.handle` may be empty, and the
registrations that are still waiting give back the handles 0012 made for them:
nobody has confirmed those addresses, and a name nobody claimed should not be taken.

Compatible with the previous release while it runs beside this one: it writes a
handle for every account it creates, which an optional column accepts.

Revision ID: 0013
Revises: 0012
Create Date: 2026-10-12 15:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OFFICIAL_USER_ID = "00000000-0000-4000-8000-00000000f1f1"
# No password ("!") and no confirmed address: a registration whose link is unopened.
WAITING = (
    "password_hash = '!' AND email_verified_at IS NULL "
    f"AND id <> '{OFFICIAL_USER_ID}' AND role <> 'root'"
)


def upgrade() -> None:
    op.alter_column("users", "handle", existing_type=sa.String(length=32), nullable=True)
    # They cannot sign in, so they have authored nothing: no address starts with these.
    op.execute(f"UPDATE users SET handle = NULL WHERE {WAITING}")


def downgrade() -> None:
    """Every account needs a handle again. A waiting registration gets one that
    cannot collide: made from its id, which no name is."""
    op.execute(
        "UPDATE users SET handle = 'user-' || substr(replace(id::text, '-', ''), 1, 20) "
        "WHERE handle IS NULL"
    )
    op.alter_column("users", "handle", existing_type=sa.String(length=32), nullable=False)
