"""Move content between the content directory and the database.

    python -m scripts.content_sync export            # database -> files
    python -m scripts.content_sync import --force    # files -> database (overwrites edits!)

At runtime the database is the source of truth: it is seeded from the directory
once, and the editor changes it from then on. `export` writes what the editor
produced back into the directory, so that it can be reviewed, committed and shipped
as the seed of the next release. `import` does the opposite, for content authored
in files; it replaces everything in the database, hence `--force`.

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

from app.content.repository import (
    ContentError,
    Documents,
    FsDocuments,
    MemoryDocuments,
    load_bundle,
)
from app.content.store import lock_for_write, read_documents, replace_documents, seed_if_empty
from app.content.validation import find_problems
from app.core.config import Settings, get_settings
from app.core.db import Database

# Lets editors (VS Code and others) validate and complete the exported files.
_SCHEMAS = {"course.json": "course", "topic.json": "topic", "lesson.json": "lesson"}


def _schema_ref(path: str) -> str | None:
    name = path.rsplit("/", 1)[-1]
    kind = "glossary" if path.startswith("glossary/") else _SCHEMAS.get(name)
    if kind is None:
        return None
    depth = path.count("/")
    return f"{'../' * depth if depth else './'}schemas/{kind}.schema.json"


def write_files(documents: Documents, root: Path) -> int:
    """Write documents as pretty-printed JSON files under `root`; returns how many."""
    for path, body in documents.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        schema = _schema_ref(path)
        content = {"$schema": schema, **body} if schema else body
        text = json.dumps(content, indent=2, ensure_ascii=False) + "\n"
        target.write_text(text, encoding="utf-8", newline="\n")
    return len(documents)


async def export_content(settings: Settings, root: Path) -> int:
    database = Database(settings)
    try:
        async with database.session_factory() as session:
            documents = await read_documents(session)
        # Only what the course actually refers to, exactly as the application loads it.
        return write_files(load_bundle(MemoryDocuments(documents)).documents, root)
    finally:
        await database.dispose()


async def import_content(settings: Settings, root: Path) -> tuple[int, list[str]]:
    """Replace the stored content with the directory's.

    Returns how many documents were stored and the warnings about them. Content with
    errors is refused and the database is left as it was.
    """
    bundle = load_bundle(FsDocuments(root))
    problems = find_problems(bundle, lenient_translations=True)
    errors = [str(problem) for problem in problems if problem.severity == "error"]
    if errors:
        raise ContentError(errors)
    database = Database(settings)
    try:
        if not await seed_if_empty(database.session_factory, bundle.documents):
            async with database.session_factory() as session, session.begin():
                await lock_for_write(session)
                await replace_documents(session, bundle.documents)
        warnings = [str(problem) for problem in problems if problem.severity == "warning"]
        return len(bundle.documents), warnings
    finally:
        await database.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=["export", "import"])
    parser.add_argument("--content-dir", type=Path, default=get_settings().content_dir)
    parser.add_argument("--force", action="store_true", help="required for import")
    args = parser.parse_args()
    settings = get_settings()

    try:
        if args.action == "export":
            count = asyncio.run(export_content(settings, args.content_dir))
            print(f"exported {count} documents to {args.content_dir}")
            return 0
        if not args.force:
            print(
                "ERROR import replaces all content in the database, including edits made "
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
