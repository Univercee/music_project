"""addresses: accounts get a handle, content is identified by author/course/lesson

NOT compatible with the previous release: it changes the id of every course, topic
and lesson, and everything that refers to them. Stop the backend of the previous
release before applying it (docs/operations.md, "Адреса курсов и уроков").

- `users.handle`: the account in addresses, made from its display name. The owner
  of the official course is named after the product (the environment variable
  APP_NAME, "EasyMusic" without it) when it still carries the name earlier
  migrations gave it: the application renames it at its next start, and its handle
  must be the one that goes with that name. The variable is read here, not through
  the application's settings: a migration does what it did whatever they become.
- The id of a course becomes `handle/course`, of its topics and lessons
  `handle/course/name`, of a lesson that stands alone `handle/-/name`. The last
  part is the id the thing had, so nothing inside the stored documents changes.
- Attempts, progress, access grants and moderation cases follow.

Revision ID: 0012
Revises: 0011
Create Date: 2026-10-12 09:00:00
"""

import os
import re
import unicodedata
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OFFICIAL_USER_ID = "00000000-0000-4000-8000-00000000f1f1"
# What migration 0003 called the owner of the official course, before anybody else did.
PLACEHOLDER_NAMES = {"FiftyMinutesLearn"}
ID_LENGTH = 200
TARGET_LENGTH = 265

# (table, column, referred table, constraint, on delete): rewritten ids pass through
# these, so they are taken away for the duration and put back unchanged.
FOREIGN_KEYS = [
    ("topics", "course_id", "courses", "fk_topics_course_id_courses"),
    ("lessons", "course_id", "courses", "fk_lessons_course_id_courses"),
    ("lessons", "topic_id", "topics", "fk_lessons_topic_id_topics"),
    ("access_grants", "course_id", "courses", "fk_access_grants_course_id_courses"),
    ("access_grants", "lesson_id", "lessons", "fk_access_grants_lesson_id_lessons"),
]
# (table, column, old length, new length)
WIDTHS = [
    ("courses", "id", 64, ID_LENGTH),
    ("topics", "id", 64, ID_LENGTH),
    ("topics", "course_id", 64, ID_LENGTH),
    ("lessons", "id", 64, ID_LENGTH),
    ("lessons", "course_id", 64, ID_LENGTH),
    ("lessons", "topic_id", 64, ID_LENGTH),
    ("access_grants", "course_id", 64, ID_LENGTH),
    ("access_grants", "lesson_id", 64, ID_LENGTH),
    ("lesson_progress", "lesson_id", 64, ID_LENGTH),
    ("topic_progress", "topic_id", 64, ID_LENGTH),
    ("attempts", "target_id", 160, TARGET_LENGTH),
    ("attempts", "root_id", 64, ID_LENGTH),
    ("moderation_cases", "target_id", 64, ID_LENGTH),
]

# What app.core.slugs and app.auth.handles did when this migration was written. Kept
# here, not imported: a migration must go on doing what it did, whatever they become.
_CYRILLIC = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu",
    "я": "ya", "і": "i", "ї": "yi", "є": "ye", "ґ": "g", "ў": "u",
}  # fmt: skip
_RESERVED = {
    "access", "glossary", "help", "history", "join", "login", "moderation", "register",
    "settings", "studio", "teaching", "verify-email", "api", "assets", "locales", "static",
    "fonts", "admin", "administrator", "support", "system", "official", "moderator", "about",
    "account", "accounts", "auth", "catalog", "content", "course", "courses", "docs", "hub",
    "lesson", "lessons", "me", "new", "search", "topic", "topics", "user", "users",
}  # fmt: skip


def _handle_base(name: str) -> str:
    lowered = unicodedata.normalize("NFKC", name).lower()
    latin = "".join(_CYRILLIC.get(char, char) for char in lowered)
    plain = unicodedata.normalize("NFKD", latin).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:28].strip("-") or "user"
    return slug if len(slug) >= 3 else f"{slug}-user"


def _free(base: str, taken: set[str]) -> str:
    if base not in taken:
        return base
    number = 2
    while f"{base[: 32 - len(str(number)) - 1].rstrip('-')}-{number}" in taken:
        number += 1
    return f"{base[: 32 - len(str(number)) - 1].rstrip('-')}-{number}"


def upgrade() -> None:
    connection = op.get_bind()

    # --------------------------------------------------------------------- handles
    op.add_column("users", sa.Column("handle", sa.String(length=32), nullable=True))
    taken = set(_RESERVED)
    named: list[dict[str, object]] = []
    # The oldest account of a name keeps the plain handle.
    for user_id, name in connection.execute(
        sa.text("SELECT id, display_name FROM users ORDER BY created_at, id")
    ).all():
        if str(user_id) == OFFICIAL_USER_ID and name in PLACEHOLDER_NAMES:
            name = os.environ.get("APP_NAME") or "EasyMusic"
        handle = _free(_handle_base(name), taken)
        taken.add(handle)
        named.append({"handle": handle, "id": user_id})
    if named:
        # One round trip for all of them, however many accounts there are.
        connection.execute(sa.text("UPDATE users SET handle = :handle WHERE id = :id"), named)
    op.alter_column("users", "handle", nullable=False)
    op.create_unique_constraint(op.f("uq_users_handle"), "users", ["handle"])

    # ------------------------------------------------------------------------- ids
    for table, column, _, constraint in FOREIGN_KEYS:
        op.drop_constraint(op.f(constraint), table, type_="foreignkey")
    for table, column, old, new in WIDTHS:
        op.alter_column(
            table, column, type_=sa.String(length=new), existing_type=sa.String(length=old)
        )

    # What every id becomes, worked out before any of them is changed.
    op.execute(
        "CREATE TEMP TABLE easymusic_course_map ON COMMIT DROP AS "
        "SELECT c.id AS old, u.handle || '/' || c.id AS new "
        "FROM courses c JOIN users u ON u.id = c.owner_id"
    )
    op.execute(
        "CREATE TEMP TABLE easymusic_topic_map ON COMMIT DROP AS "
        "SELECT t.id AS old, m.new || '/' || t.id AS new "
        "FROM topics t JOIN easymusic_course_map m ON m.old = t.course_id"
    )
    op.execute(
        "CREATE TEMP TABLE easymusic_lesson_map ON COMMIT DROP AS "
        "SELECT l.id AS old, "
        "CASE WHEN l.course_id IS NULL THEN u.handle || '/-/' || l.id "
        "ELSE m.new || '/' || l.id END AS new "
        "FROM lessons l JOIN users u ON u.id = l.owner_id "
        "LEFT JOIN easymusic_course_map m ON m.old = l.course_id"
    )

    # Whatever refers to a lesson, a topic or a course, then the things themselves.
    # Attempts and progress of content that no longer exists keep the id they had:
    # nothing can be opened by it either way.
    for statement in (
        "UPDATE attempts a SET target_id = m.new || '/' || split_part(a.target_id, '/', 2) "
        "FROM easymusic_lesson_map m "
        "WHERE a.kind = 'practice' AND m.old = split_part(a.target_id, '/', 1)",
        "UPDATE attempts a SET target_id = m.new FROM easymusic_lesson_map m "
        "WHERE a.kind = 'lesson_test' AND m.old = a.target_id",
        "UPDATE attempts a SET target_id = m.new FROM easymusic_topic_map m "
        "WHERE a.kind = 'topic_check' AND m.old = a.target_id",
        "UPDATE attempts a SET root_id = m.new FROM easymusic_course_map m "
        "WHERE a.root_kind = 'course' AND m.old = a.root_id",
        "UPDATE attempts a SET root_id = m.new FROM easymusic_lesson_map m "
        "WHERE a.root_kind = 'lesson' AND m.old = a.root_id",
        "UPDATE lesson_progress p SET lesson_id = m.new FROM easymusic_lesson_map m "
        "WHERE m.old = p.lesson_id",
        "UPDATE topic_progress p SET topic_id = m.new FROM easymusic_topic_map m "
        "WHERE m.old = p.topic_id",
        "UPDATE moderation_cases c SET target_id = m.new FROM easymusic_course_map m "
        "WHERE c.target_kind = 'course' AND m.old = c.target_id",
        "UPDATE moderation_cases c SET target_id = m.new FROM easymusic_lesson_map m "
        "WHERE c.target_kind = 'lesson' AND m.old = c.target_id",
        "UPDATE access_grants g SET course_id = m.new FROM easymusic_course_map m "
        "WHERE m.old = g.course_id",
        "UPDATE access_grants g SET lesson_id = m.new FROM easymusic_lesson_map m "
        "WHERE m.old = g.lesson_id",
        "UPDATE lessons l SET topic_id = m.new FROM easymusic_topic_map m WHERE m.old = l.topic_id",
        "UPDATE lessons l SET course_id = m.new FROM easymusic_course_map m WHERE m.old = l.course_id",
        "UPDATE lessons l SET id = m.new FROM easymusic_lesson_map m WHERE m.old = l.id",
        "UPDATE topics t SET course_id = m.new FROM easymusic_course_map m WHERE m.old = t.course_id",
        "UPDATE topics t SET id = m.new FROM easymusic_topic_map m WHERE m.old = t.id",
        "UPDATE courses c SET id = m.new FROM easymusic_course_map m WHERE m.old = c.id",
    ):
        op.execute(statement)

    for table, column, referred, constraint in FOREIGN_KEYS:
        op.create_foreign_key(
            op.f(constraint), table, referred, [column], ["id"], ondelete="CASCADE"
        )


def downgrade() -> None:
    """Back to ids without an author: the last part of each address.

    Possible only while no two authors have a course, topic or lesson of the same
    name, which the previous release could not have had either: otherwise the ids
    collide and the migration stops, leaving everything as it is.
    """
    last = "regexp_replace({column}, '^.*/', '')"
    for table, column, _, constraint in FOREIGN_KEYS:
        op.drop_constraint(op.f(constraint), table, type_="foreignkey")
    for statement in (
        # A practice target is a lesson and a step: its last two parts.
        "UPDATE attempts SET target_id = regexp_replace(target_id, '^.*/([^/]+/[^/]+)$', '\\1') "
        "WHERE kind = 'practice'",
        f"UPDATE attempts SET target_id = {last.format(column='target_id')} "
        "WHERE kind <> 'practice'",
        f"UPDATE attempts SET root_id = {last.format(column='root_id')} WHERE root_id IS NOT NULL",
        f"UPDATE lesson_progress SET lesson_id = {last.format(column='lesson_id')}",
        f"UPDATE topic_progress SET topic_id = {last.format(column='topic_id')}",
        f"UPDATE moderation_cases SET target_id = {last.format(column='target_id')} "
        "WHERE target_kind IN ('course', 'lesson')",
        f"UPDATE access_grants SET course_id = {last.format(column='course_id')}, "
        f"lesson_id = {last.format(column='lesson_id')}",
        f"UPDATE lessons SET id = {last.format(column='id')}, "
        f"course_id = {last.format(column='course_id')}, "
        f"topic_id = {last.format(column='topic_id')}",
        f"UPDATE topics SET id = {last.format(column='id')}, "
        f"course_id = {last.format(column='course_id')}",
        f"UPDATE courses SET id = {last.format(column='id')}",
    ):
        op.execute(statement)
    for table, column, old, new in WIDTHS:
        op.alter_column(
            table, column, type_=sa.String(length=old), existing_type=sa.String(length=new)
        )
    for table, column, referred, constraint in FOREIGN_KEYS:
        op.create_foreign_key(
            op.f(constraint), table, referred, [column], ["id"], ondelete="CASCADE"
        )
    op.drop_constraint(op.f("uq_users_handle"), "users", type_="unique")
    op.drop_column("users", "handle")
