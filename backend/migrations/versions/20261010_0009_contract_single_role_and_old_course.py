"""contract: drop what only the single-role release needed

NOT compatible with the release before roles and the catalog: apply it only once
no replica of that release is running (docs/operations.md, "Обновление в два шага").
Everything here removes something the expanding migrations 0003 and 0004 kept
alive for that release:

- `users.role`, the single role. Accounts that release wrote while both ran get
  their rows in `user_roles` first.
- the default that marked such accounts as confirmed.
- the course as documents in `content_documents`, and the trigger that froze it.
  Attempts that release started meanwhile are tied to the course they were in.

Revision ID: 0009
Revises: 0008
Create Date: 2026-10-10 02:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OFFICIAL_USER_ID = "00000000-0000-4000-8000-00000000f1f1"


def upgrade() -> None:
    bind = op.get_bind()
    # An account with no role rows was written by the previous release: its role
    # is still only in the column that is about to go. (The owner of the official
    # course is not such an account: it gets its role when it gets its credentials.)
    bind.execute(
        sa.text(
            """
            WITH bare AS (
                SELECT id, role FROM users u
                WHERE u.id <> :official
                  AND NOT EXISTS (SELECT 1 FROM user_roles r WHERE r.user_id = u.id)
            )
            INSERT INTO user_roles (user_id, role)
            SELECT id, 'student' FROM bare
            UNION ALL
            SELECT id, 'admin' FROM bare WHERE role = 'admin'
            """
        ),
        {"official": OFFICIAL_USER_ID},
    )
    op.drop_column("users", "role")
    op.alter_column("users", "email_verified_at", server_default=None)

    # Whatever was attempted through the previous release was in the one course it knew.
    bind.execute(
        sa.text(
            """
            UPDATE attempts SET root_kind = 'course', root_id = official.id
            FROM (
                SELECT id FROM courses WHERE owner_id = :owner ORDER BY created_at, id LIMIT 1
            ) AS official
            WHERE attempts.root_id IS NULL
            """
        ),
        {"owner": OFFICIAL_USER_ID},
    )

    op.execute("DROP TRIGGER content_documents_frozen ON content_documents")
    op.execute("DROP FUNCTION content_documents_frozen()")
    # The course lives in the catalog; only the glossaries are documents now.
    op.execute("DELETE FROM content_documents WHERE path NOT LIKE 'glossary/%'")


def downgrade() -> None:
    """Brings the shape back, not the course documents: those are gone for good."""
    op.execute(
        """
        CREATE FUNCTION content_documents_frozen() RETURNS trigger AS $$
        BEGIN
            IF COALESCE(NEW.path, OLD.path) NOT LIKE 'glossary/%' THEN
                RAISE EXCEPTION
                    'courses are stored in the catalog now; this release cannot change %',
                    COALESCE(NEW.path, OLD.path);
            END IF;
            RETURN COALESCE(NEW, OLD);
        END
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        "CREATE TRIGGER content_documents_frozen BEFORE INSERT OR UPDATE OR DELETE "
        "ON content_documents FOR EACH ROW EXECUTE FUNCTION content_documents_frozen()"
    )
    op.alter_column("users", "email_verified_at", server_default=sa.text("now()"))
    op.add_column(
        "users",
        sa.Column("role", sa.String(length=16), server_default="user", nullable=False),
    )
    op.execute(
        "UPDATE users SET role = 'admin' WHERE EXISTS ("
        "SELECT 1 FROM user_roles r WHERE r.user_id = users.id AND r.role = 'admin')"
    )
