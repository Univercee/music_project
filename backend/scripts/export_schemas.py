"""Export generated contracts: JSON Schema for content files and the OpenAPI document.

    python -m scripts.export_schemas           # write
    python -m scripts.export_schemas --check   # fail if the committed files are stale (CI)

The Pydantic models are the source of truth. Content authors get editor completion
from the JSON Schemas; the frontend generates its API types from openapi.json and
tests its content editor against a fixture of real editor API output.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from app.authoring.drafts import to_draft
from app.authoring.templates import templates
from app.content.models import Course, Glossary, Lesson, Topic
from app.content.repository import COURSE_PATH, FsContentRepository, lesson_path, topic_path
from app.core.config import get_settings
from app.exercises.editor_schema import editor_schemas, widgets_used
from app.main import create_app

BACKEND_DIR = Path(__file__).resolve().parents[1]
FIXTURES = BACKEND_DIR.parent / "frontend" / "src" / "test" / "fixtures"
EDITOR_FIXTURE = FIXTURES / "editor.json"
EXERCISE_TYPES_FIXTURE = FIXTURES / "exercise-types.json"


def documents(content_dir: Path) -> dict[Path, dict[str, Any]]:
    """Every generated file and what it should contain."""
    schemas: dict[str, type[BaseModel]] = {
        "course": Course,
        "topic": Topic,
        "lesson": Lesson,
        "glossary": Glossary,
    }
    documents: dict[Path, dict[str, Any]] = {
        content_dir / "schemas" / f"{name}.schema.json": model.model_json_schema(by_alias=True)
        for name, model in schemas.items()
    }
    documents[BACKEND_DIR / "openapi.json"] = create_app().openapi()
    # Skipped where there is no frontend checkout (the backend's runtime image).
    if EDITOR_FIXTURE.parent.parent.exists():
        documents[EDITOR_FIXTURE] = editor_fixture(content_dir)
        # The schemas the exercise forms are built from, exactly as the API serves them.
        exercise_types = editor_schemas()
        documents[EXERCISE_TYPES_FIXTURE] = {
            "types": exercise_types,
            "widgets": sorted(widgets_used(exercise_types)),
        }
    return documents


def editor_fixture(content_dir: Path) -> dict[str, Any]:
    """What the content editor API returns for the repository's content.

    The frontend tests its forms against this, so they are exercised with exactly
    what the server sends: real templates and the draft of a real lesson.
    """
    bundle = FsContentRepository(content_dir).load()
    locales = bundle.course.locales
    lesson_id = next(iter(bundle.lessons))
    topic_id = bundle.lesson_topic[lesson_id]
    return {
        "locales": locales,
        "defaultLocale": bundle.course.default_locale,
        "templates": templates(locales),
        "course": to_draft(
            bundle.documents[COURSE_PATH], bundle.course, bundle.messages["course"], locales
        ),
        "topic": to_draft(
            bundle.documents[topic_path(topic_id)],
            bundle.topics[topic_id],
            bundle.messages[f"topic:{topic_id}"],
            locales,
        ),
        "lesson": to_draft(
            bundle.documents[lesson_path(topic_id, lesson_id)],
            bundle.lessons[lesson_id],
            bundle.messages[f"lesson:{lesson_id}"],
            locales,
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--content-dir", type=Path, default=get_settings().content_dir)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    stale: list[Path] = []
    for path, document in documents(args.content_dir).items():
        text = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                stale.append(path)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {path}")

    for path in stale:
        print(
            f"ERROR {path} is out of date; run `python -m scripts.export_schemas`", file=sys.stderr
        )
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
