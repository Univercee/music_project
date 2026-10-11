"""catalog: courses, topics and lessons as rows with an owner

Expand step. The course that lived in content_documents is copied into the new
tables and handed to the official account. The old documents stay where they
are, so replicas of the previous release keep serving the course as it was at
this moment; a trigger refuses their writes to it, which would otherwise be lost
without a trace. The contract migration removes the documents and the trigger.

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-09 18:00:00
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OFFICIAL_USER_ID = "00000000-0000-4000-8000-00000000f1f1"
JSONB = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")

_VISIBILITY = "visibility IN ('private', 'public')"
_MODERATION = "moderation_state IN ('ok', 'under_review', 'blocked')"


def _authored(name: str) -> list[sa.Column[Any]]:
    """Columns shared by courses and lessons."""
    return [
        sa.Column("visibility", sa.String(length=16), nullable=False),
        sa.Column("archived", sa.Boolean(), nullable=False),
        sa.Column("moderation_state", sa.String(length=16), nullable=False),
        sa.Column("body", sa.JSON(), nullable=False),
        sa.Column("texts", sa.JSON(), nullable=False),
        sa.Column("summary", JSONB, nullable=False),
        sa.Column("search_text", sa.Text(), nullable=False),
        sa.Column("version", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint(_VISIBILITY, name=op.f(f"ck_{name}_known_visibility")),
        sa.CheckConstraint(_MODERATION, name=op.f(f"ck_{name}_known_moderation_state")),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name=op.f(f"fk_{name}_owner_id_users"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name=op.f(f"fk_{name}_updated_by_users"),
            ondelete="SET NULL",
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "courses",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        *_authored("courses"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_courses")),
    )
    op.create_index(op.f("ix_courses_owner_id"), "courses", ["owner_id"], unique=False)
    op.create_table(
        "topics",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("course_id", sa.String(length=64), nullable=False),
        sa.Column("body", sa.JSON(), nullable=False),
        sa.Column("texts", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_topics_course_id_courses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_topics")),
    )
    op.create_index(op.f("ix_topics_course_id"), "topics", ["course_id"], unique=False)
    op.create_table(
        "lessons",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.String(length=64), nullable=True),
        sa.Column("topic_id", sa.String(length=64), nullable=True),
        sa.Column("locales", JSONB, nullable=True),
        sa.Column("default_locale", sa.String(length=16), nullable=True),
        *_authored("lessons"),
        sa.CheckConstraint(
            "(course_id IS NULL) = (topic_id IS NULL)",
            name=op.f("ck_lessons_in_a_topic_or_alone"),
        ),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_lessons_course_id_courses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["topic_id"], ["topics.id"], name=op.f("fk_lessons_topic_id_topics"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lessons")),
    )
    op.create_index(op.f("ix_lessons_course_id"), "lessons", ["course_id"], unique=False)
    op.create_index(op.f("ix_lessons_owner_id"), "lessons", ["owner_id"], unique=False)

    op.add_column("attempts", sa.Column("root_kind", sa.String(length=16), nullable=True))
    op.add_column("attempts", sa.Column("root_id", sa.String(length=64), nullable=True))
    op.create_index(
        "ix_attempts_user_finished", "attempts", ["user_id", "finished_at"], unique=False
    )

    course_id = _copy_course(op.get_bind())
    if course_id is not None:
        # Everything attempted so far belongs to the one course there was.
        op.get_bind().execute(
            sa.text("UPDATE attempts SET root_kind = 'course', root_id = :course"),
            {"course": course_id},
        )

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


# ------------------------------------------------------------------ the data step
# A copy of what app.content.catalog_store does: a migration must keep working
# when that module has moved on.


def _localized(texts: dict[str, Any], key: str | None) -> dict[str, str]:
    if not key:
        return {}
    return {
        locale: bundle[key]
        for locale, bundle in texts.items()
        if isinstance(bundle.get(key), str) and bundle[key].strip()
    }


def _search(*groups: dict[str, str]) -> str:
    return " ".join(text.lower() for group in groups for text in group.values())


def _copy_course(connection: sa.Connection) -> str | None:
    """Turn the documents of the old single course into rows. Returns the course id."""
    documents: dict[str, Any] = dict(
        connection.execute(sa.text("SELECT path, body FROM content_documents")).all()
    )
    course = documents.get("course.json")
    if course is None:
        return None  # a new installation: the application seeds it on first start

    locales: list[str] = course["locales"]
    now = datetime.now(UTC)
    metadata = sa.MetaData()
    courses = sa.Table("courses", metadata, autoload_with=connection)
    topics = sa.Table("topics", metadata, autoload_with=connection)
    lessons = sa.Table("lessons", metadata, autoload_with=connection)

    def texts_of(prefix: str) -> dict[str, Any]:
        return {
            locale: documents[f"{prefix}i18n/{locale}.json"]
            for locale in locales
            if f"{prefix}i18n/{locale}.json" in documents
        }

    course_texts = texts_of("")
    shown_topics = 0
    shown_lessons = 0
    topic_rows: list[dict[str, Any]] = []
    lesson_rows: list[dict[str, Any]] = []
    for topic_id in course["topics"]:
        topic = documents[f"topics/{topic_id}/topic.json"]
        topic_rows.append(
            {
                "id": topic_id,
                "course_id": course["id"],
                "body": topic,
                "texts": texts_of(f"topics/{topic_id}/"),
                "updated_at": now,
            }
        )
        visible = 0
        for lesson_id in topic.get("lessons", []):
            prefix = f"topics/{topic_id}/lessons/{lesson_id}/"
            lesson = documents[f"{prefix}lesson.json"]
            lesson_texts = texts_of(prefix)
            title = _localized(lesson_texts, lesson.get("title"))
            description = _localized(lesson_texts, lesson.get("description"))
            visible += not lesson.get("retired", False)
            lesson_rows.append(
                {
                    "id": lesson_id,
                    "owner_id": OFFICIAL_USER_ID,
                    "course_id": course["id"],
                    "topic_id": topic_id,
                    "visibility": "private",
                    "archived": False,
                    "moderation_state": "ok",
                    "body": lesson,
                    "texts": lesson_texts,
                    "summary": {
                        "title": title,
                        "description": description,
                        "estimatedMinutes": lesson.get("estimatedMinutes", 50),
                        "stepCount": len(lesson.get("steps", [])),
                    },
                    "search_text": _search(title, description),
                    "version": 1,
                    "created_at": now,
                    "updated_at": now,
                }
            )
        if not topic.get("retired", False):
            shown_topics += 1
            shown_lessons += visible

    title = _localized(course_texts, course.get("title"))
    connection.execute(
        courses.insert().values(
            id=course["id"],
            owner_id=OFFICIAL_USER_ID,
            # It was open to everyone, and stays so.
            visibility="public",
            archived=False,
            moderation_state="ok",
            body=course,
            texts=course_texts,
            summary={
                "title": title,
                "locales": locales,
                "defaultLocale": course.get("defaultLocale"),
                "topicCount": shown_topics,
                "lessonCount": shown_lessons,
            },
            search_text=_search(title),
            version=1,
            created_at=now,
            updated_at=now,
        )
    )
    if topic_rows:
        connection.execute(topics.insert(), topic_rows)
    if lesson_rows:
        connection.execute(lessons.insert(), lesson_rows)
    return str(course["id"])


def downgrade() -> None:
    op.execute("DROP TRIGGER content_documents_frozen ON content_documents")
    op.execute("DROP FUNCTION content_documents_frozen()")
    op.drop_index("ix_attempts_user_finished", table_name="attempts")
    op.drop_column("attempts", "root_id")
    op.drop_column("attempts", "root_kind")
    op.drop_index(op.f("ix_lessons_owner_id"), table_name="lessons")
    op.drop_index(op.f("ix_lessons_course_id"), table_name="lessons")
    op.drop_table("lessons")
    op.drop_index(op.f("ix_topics_course_id"), table_name="topics")
    op.drop_table("topics")
    op.drop_index(op.f("ix_courses_owner_id"), table_name="courses")
    op.drop_table("courses")
