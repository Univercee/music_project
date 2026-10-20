"""expand: one role per account

An account had a set of roles (`user_roles`); from now on it has one, in
`users.role`. Each account keeps the highest of the roles it had:
root > admin > teacher > student.

Compatible with the previous release, which goes on reading and writing
`user_roles` while replicas of both run. Three triggers keep the two in step:

- a role set in `users.role` (this release) rewrites the account's rows in
  `user_roles` to the set the previous release gave that role;
- rows written to `user_roles` (the previous release) set `users.role` to the
  highest of them;
- an account inserted without rows (this release) gets them when its
  transaction commits. Deferred, because the previous release inserts the
  account first and its rows after: giving it rows at once would collide with those.

The table and the triggers go in 0011, once no replica of the previous release runs.

Revision ID: 0010
Revises: 0009
Create Date: 2026-10-11 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

HIGHEST = """
    CASE
        WHEN bool_or(role = 'root') THEN 'root'
        WHEN bool_or(role = 'admin') THEN 'admin'
        WHEN bool_or(role = 'teacher') THEN 'teacher'
        ELSE 'student'
    END
"""

# One statement each: the driver does not take several in one call.
FUNCTIONS = [
    # The set of roles the previous release gave an account of this role.
    """
CREATE FUNCTION easymusic_legacy_roles(single text) RETURNS text[] LANGUAGE sql IMMUTABLE AS $$
    SELECT CASE single
        WHEN 'root' THEN ARRAY['admin', 'root']
        WHEN 'admin' THEN ARRAY['student', 'admin']
        WHEN 'teacher' THEN ARRAY['student', 'teacher']
        ELSE ARRAY['student']
    END
$$
""",
    """
CREATE FUNCTION easymusic_role_to_rows() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    DELETE FROM user_roles WHERE user_id = NEW.id;
    INSERT INTO user_roles (user_id, role) SELECT NEW.id, unnest(easymusic_legacy_roles(NEW.role));
    RETURN NULL;
END
$$
""",
    """
CREATE FUNCTION easymusic_rows_for_new_account() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM user_roles WHERE user_id = NEW.id) THEN
        INSERT INTO user_roles (user_id, role)
        SELECT id, unnest(easymusic_legacy_roles(role)) FROM users WHERE id = NEW.id;
    END IF;
    RETURN NULL;
END
$$
""",
    f"""
CREATE FUNCTION easymusic_rows_to_role() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    account uuid := COALESCE(NEW.user_id, OLD.user_id);
BEGIN
    UPDATE users SET role = held.role
    FROM (SELECT {HIGHEST} AS role FROM user_roles WHERE user_id = account HAVING count(*) > 0) held
    WHERE users.id = account AND users.role IS DISTINCT FROM held.role;
    RETURN NULL;
END
$$
""",
]

# pg_trigger_depth() = 0 in a WHEN: the row was changed by a statement of the
# application, not from inside another of these triggers. That is what stops the loop.
TRIGGERS = [
    """
CREATE TRIGGER easymusic_role_to_rows AFTER UPDATE OF role ON users
    FOR EACH ROW WHEN (pg_trigger_depth() = 0 AND OLD.role IS DISTINCT FROM NEW.role)
    EXECUTE FUNCTION easymusic_role_to_rows()
""",
    """
CREATE CONSTRAINT TRIGGER easymusic_rows_for_new_account AFTER INSERT ON users
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
    EXECUTE FUNCTION easymusic_rows_for_new_account()
""",
    """
CREATE TRIGGER easymusic_rows_to_role AFTER INSERT OR DELETE ON user_roles
    FOR EACH ROW WHEN (pg_trigger_depth() = 0)
    EXECUTE FUNCTION easymusic_rows_to_role()
""",
]


def upgrade() -> None:
    op.add_column("users", sa.Column("role", sa.String(16), server_default="student", nullable=False))
    op.execute(
        f"""
        UPDATE users SET role = held.role
        FROM (SELECT user_id, {HIGHEST} AS role FROM user_roles GROUP BY user_id) held
        WHERE users.id = held.user_id
        """
    )
    op.create_check_constraint(
        op.f("ck_users_known_role"), "users", "role IN ('student', 'teacher', 'admin', 'root')"
    )
    op.create_index(
        "uq_users_single_root", "users", ["role"], unique=True, postgresql_where=sa.text("role = 'root'")
    )
    for statement in (*FUNCTIONS, *TRIGGERS):
        op.execute(statement)


def downgrade() -> None:
    op.execute("DROP TRIGGER easymusic_rows_to_role ON user_roles")
    op.execute("DROP TRIGGER easymusic_rows_for_new_account ON users")
    op.execute("DROP TRIGGER easymusic_role_to_rows ON users")
    op.execute("DROP FUNCTION easymusic_rows_to_role()")
    op.execute("DROP FUNCTION easymusic_rows_for_new_account()")
    op.execute("DROP FUNCTION easymusic_role_to_rows()")
    op.execute("DROP FUNCTION easymusic_legacy_roles(text)")
    op.drop_index("uq_users_single_root", table_name="users")
    op.drop_constraint(op.f("ck_users_known_role"), "users", type_="check")
    op.drop_column("users", "role")
