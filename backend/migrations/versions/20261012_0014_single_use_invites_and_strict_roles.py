"""invitations work once and for a week; a teacher is nobody's student

Two rules become the schema's and the data's:

- An invitation always expires: `teacher_invites.expires_at` is required, and no
  invitation outlives a week from the day it was made. One that somebody joined
  through (`uses > 0`) is spent, which needs no change here.
- A teacher has students and a student has teachers, and no account has both. Links
  that say otherwise (a teacher who joined a colleague, a student who used to be a
  teacher) are removed with the access they gave, and invitations of accounts that
  are not teachers stop working.

The release before this one could make an invitation without an expiry, which the
required column refuses: migrate after it has stopped.

Revision ID: 0014
Revises: 0013
Create Date: 2026-10-12 19:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WEEK = "created_at + interval '7 days'"


def upgrade() -> None:
    op.execute(
        f"UPDATE teacher_invites SET expires_at = LEAST(COALESCE(expires_at, {WEEK}), {WEEK})"
    )
    op.alter_column(
        "teacher_invites", "expires_at", existing_type=sa.DateTime(timezone=True), nullable=False
    )
    op.execute(
        "UPDATE teacher_invites i SET revoked_at = now() FROM users u "
        "WHERE u.id = i.teacher_id AND u.role <> 'teacher' AND i.revoked_at IS NULL"
    )
    op.execute(
        "DELETE FROM teacher_students l USING users t, users s "
        "WHERE t.id = l.teacher_id AND s.id = l.student_id "
        "AND (t.role <> 'teacher' OR s.role <> 'student')"
    )
    # Access is given to the author's own students: without the link there is none.
    op.execute(
        "DELETE FROM access_grants g WHERE NOT EXISTS ("
        "SELECT 1 FROM teacher_students l WHERE l.student_id = g.student_id "
        "AND l.teacher_id = COALESCE("
        "(SELECT c.owner_id FROM courses c WHERE c.id = g.course_id), "
        "(SELECT e.owner_id FROM lessons e WHERE e.id = g.lesson_id)))"
    )


def downgrade() -> None:
    """The column is optional again. Links and access that were removed stay removed."""
    op.alter_column(
        "teacher_invites", "expires_at", existing_type=sa.DateTime(timezone=True), nullable=True
    )
