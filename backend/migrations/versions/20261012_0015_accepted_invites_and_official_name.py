"""an invitation records who accepted it and when; the official name is settled

- `teacher_invites.uses` counted the students who joined through a code, from the
  time a code worked for many. A code works once now, so the count is replaced by
  what there is to say about that one time: `accepted_at` and `accepted_by`. An
  invitation that was used keeps being spent: it gets the time of this migration,
  because the time it was used at was never stored.
- An official account that still carries the product's first name is given the
  current one (the environment variable FML_APP_NAME, "ProjectMusic" without it).
  The application used to look for that name at every start; it is done once here.

The release before this one writes `uses`: migrate after it has stopped.

Revision ID: 0015
Revises: 0014
Create Date: 2026-10-12 22:00:00
"""

import os
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OFFICIAL_USER_ID = "00000000-0000-4000-8000-00000000f1f1"
FIRST_NAME = "FiftyMinutesLearn"


def upgrade() -> None:
    op.add_column(
        "teacher_invites", sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("teacher_invites", sa.Column("accepted_by", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_teacher_invites_accepted_by_users"),
        "teacher_invites",
        "users",
        ["accepted_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.execute("UPDATE teacher_invites SET accepted_at = now() WHERE uses > 0")
    op.drop_column("teacher_invites", "uses")

    op.get_bind().execute(
        sa.text("UPDATE users SET display_name = :name WHERE id = :id AND display_name = :first"),
        {
            "name": os.environ.get("FML_APP_NAME") or "ProjectMusic",
            "id": OFFICIAL_USER_ID,
            "first": FIRST_NAME,
        },
    )


def downgrade() -> None:
    """The count comes back: 1 for an invitation that was accepted. Who accepted it
    and when is forgotten, and the official account keeps its name."""
    op.add_column(
        "teacher_invites",
        sa.Column("uses", sa.Integer(), nullable=False, server_default="0"),
    )
    op.execute("UPDATE teacher_invites SET uses = 1 WHERE accepted_at IS NOT NULL")
    op.alter_column("teacher_invites", "uses", server_default=None)
    op.drop_constraint(
        op.f("fk_teacher_invites_accepted_by_users"), "teacher_invites", type_="foreignkey"
    )
    op.drop_column("teacher_invites", "accepted_by")
    op.drop_column("teacher_invites", "accepted_at")
