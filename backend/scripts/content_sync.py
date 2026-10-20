"""Move a course between the content directory and the database.

    python -m scripts.content_sync export            # database -> files
    python -m scripts.content_sync import --force    # files -> database (overwrites edits!)
    python -m scripts.content_sync glossary          # glossaries only: files -> database

At runtime the database is the source of truth: it is seeded from the directory
once, and the author changes the course in the editor from then on. `export`
writes what the editor produced back into the directory, so that it can be
reviewed, committed and shipped as the seed of the next release. `import` does the
opposite, for content authored in files; it replaces that course in the database,
hence `--force`. Both also carry the glossaries, which every course shares.

`glossary` stores the glossaries of the directory and leaves every course alone: it
is how a release that adds terms or definitions reaches an existing installation.
Run it once every replica runs that release.

By default they work on the official course; `--course AUTHOR/COURSE` names another
one by its address. The release's other courses lie in `content/courses/<id>`: give
that directory as `--content-dir`, and `import` stores that course (it shares the
glossaries of `content/`).

`import` accepts what the editor accepts, so whatever `export` wrote can be read
back: a text may lack a translation (a warning), but nothing may be invalid.
`validate_content` is the stricter check, the one a release has to pass.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from sqlalchemy import select

from app.auth.models import OFFICIAL_USER_ID, User
from app.content.address import course_address
from app.content.catalog_store import (
    PUBLIC,
    CourseRow,
    LessonRow,
    TopicRow,
    create_course,
    get_course,
    read_course_documents,
    replace_course,
)
from app.content.repository import (
    COURSES_DIR,
    ContentError,
    Documents,
    MemoryDocuments,
    fs_documents,
    load_bundle,
)
from app.content.seed import official_course_id
from app.content.store import glossary_documents, read_glossaries, write_glossaries
from app.content.validation import find_glossary_problems, find_problems, find_token_problems
from app.core.config import Settings, get_settings
from app.core.db import Database

# Lets editors (VS Code and others) validate and complete the exported files.
_SCHEMAS = {"course.json": "course", "topic.json": "topic", "lesson.json": "lesson"}


def _schema_ref(path: str, nested: bool = False) -> str | None:
    """Where the schema of a document is, from the document. `nested` is a course under
    `courses/`, whose schemas are two directories further up."""
    name = path.rsplit("/", 1)[-1]
    kind = "glossary" if path.startswith("glossary/") else _SCHEMAS.get(name)
    if kind is None:
        return None
    depth = path.count("/") + (2 if nested else 0)
    return f"{'../' * depth if depth else './'}schemas/{kind}.schema.json"


def write_files(documents: Documents, root: Path) -> int:
    """Write documents as pretty-printed JSON files under `root`; returns how many.

    A course directory under `courses/` shares the glossaries of the content directory,
    so they are not written there.
    """
    nested = root.parent.name == COURSES_DIR
    if nested:
        documents = {k: v for k, v in documents.items() if not k.startswith("glossary/")}
    for path, body in documents.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        schema = _schema_ref(path, nested)
        content = {"$schema": schema, **body} if schema else body
        text = json.dumps(content, indent=2, ensure_ascii=False) + "\n"
        target.write_text(text, encoding="utf-8", newline="\n")
    return len(documents)


async def export_content(settings: Settings, root: Path, course_id: str | None = None) -> int:
    database = Database(settings)
    try:
        async with database.session_factory() as session:
            course_id = course_id or await official_course_id(session, OFFICIAL_USER_ID)
            course = await get_course(session, course_id) if course_id else None
            if course is None:
                raise ContentError(f"there is no course {course_id!r} in the database")
            documents = {
                **await read_course_documents(session, course),
                **await read_glossaries(session),
            }
        # Only what the course actually refers to, exactly as the application loads it.
        return write_files(load_bundle(MemoryDocuments(documents)).documents, root)
    finally:
        await database.dispose()


async def import_content(settings: Settings, root: Path) -> tuple[int, list[str]]:
    """Replace the stored course, and the glossaries, with the directory's.

    The course is the official account's course of the name the directory gives it
    (the id in its course.json). If the database does not have it yet, it is created
    as a public course of that account. Returns how many documents were stored and
    the warnings about them. Content with errors is refused and the database is left
    as it was.
    """
    bundle = load_bundle(fs_documents(root))
    problems = find_problems(bundle, lenient_translations=True)
    errors = [str(problem) for problem in problems if problem.severity == "error"]
    if errors:
        raise ContentError(errors)
    database = Database(settings)
    try:
        async with database.session_factory() as session, session.begin():
            official = await session.get(User, OFFICIAL_USER_ID)
            if official is None or official.handle is None:
                raise ContentError(
                    "the official account does not exist yet: start the application once"
                )
            course_id = course_address(official.handle, bundle.course.id)
            course = await get_course(session, course_id, lock=True)
            if course is not None:
                await replace_course(session, course, bundle.documents, None)
            else:
                await create_course(
                    session,
                    bundle.documents,
                    OFFICIAL_USER_ID,
                    course_id=course_id,
                    visibility=PUBLIC,
                )
            await write_glossaries(session, glossary_documents(bundle.documents))
        warnings = [str(problem) for problem in problems if problem.severity == "warning"]
        return len(bundle.documents), warnings
    finally:
        await database.dispose()


async def import_glossaries(settings: Settings, root: Path) -> int:
    """Replace the stored glossaries with the directory's; courses are not touched.

    Refused when the new glossaries are incomplete, or when a text of any stored
    course or lesson, whoever wrote it, refers to a term they no longer have.
    """
    bundle = load_bundle(fs_documents(root))
    documents = glossary_documents(bundle.documents)
    glossaries = bundle.glossaries
    problems = find_glossary_problems(glossaries)
    database = Database(settings)
    try:
        async with database.session_factory() as session, session.begin():
            for model, kind in ((CourseRow, "course"), (TopicRow, "topic"), (LessonRow, "lesson")):
                rows = await session.stream(select(model.id, model.texts))
                async for key, texts in rows:
                    problems += find_token_problems(f"{kind}:{key}", texts, glossaries)
            if problems:
                raise ContentError(problems)
            await write_glossaries(session, documents)
        return len(documents)
    finally:
        await database.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("action", choices=["export", "import", "glossary"])
    parser.add_argument("--content-dir", type=Path, default=get_settings().content_dir)
    parser.add_argument("--course", help="export this course instead of the official one")
    parser.add_argument("--force", action="store_true", help="required for import")
    args = parser.parse_args()
    settings = get_settings()

    try:
        if args.action == "export":
            count = asyncio.run(export_content(settings, args.content_dir, args.course))
            print(f"exported {count} documents to {args.content_dir}")
            return 0
        if args.action == "glossary":
            count = asyncio.run(import_glossaries(settings, args.content_dir))
            print(f"stored {count} glossaries from {args.content_dir}")
            return 0
        if not args.force:
            print(
                "ERROR import replaces the course in the database, including edits made "
                "in the editor. Run `export` first if they matter, then repeat with --force.",
                file=sys.stderr,
            )
            return 1
        count, warnings = asyncio.run(import_content(settings, args.content_dir))
        for warning in warnings:
            print(f"WARNING {warning}", file=sys.stderr)
        print(f"imported {count} documents from {args.content_dir}")
        return 0
    except ContentError as exc:
        for problem in exc.problems:
            print(f"ERROR {problem}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
