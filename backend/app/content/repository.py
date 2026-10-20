"""Turning content documents into a validated bundle.

Content is a set of JSON documents addressed by path ("course.json",
"topics/<id>/topic.json", ...). Where they come from is behind `DocumentSource`:
the `content/` directory (the seed that ships with a release, and what CI validates)
or the database (what the running application serves and the editor changes). The
loader is the same for both, so content is checked identically wherever it lives.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel, ValidationError

from app.content.models import Course, Glossary, Lesson, Topic

# Path of a document, always with forward slashes -> its parsed JSON.
Documents = dict[str, Any]
# bundle id -> locale -> key -> text. Bundle ids: "course", "topic:<id>", "lesson:<id>".
Messages = dict[str, dict[str, dict[str, str]]]

COURSE_PATH = "course.json"


def course_i18n_path(locale: str) -> str:
    return f"i18n/{locale}.json"


def glossary_path(locale: str) -> str:
    return f"glossary/{locale}.json"


def topic_path(topic_id: str) -> str:
    return f"topics/{topic_id}/topic.json"


def topic_i18n_path(topic_id: str, locale: str) -> str:
    return f"topics/{topic_id}/i18n/{locale}.json"


def lesson_path(topic_id: str, lesson_id: str) -> str:
    return f"topics/{topic_id}/lessons/{lesson_id}/lesson.json"


def lesson_i18n_path(topic_id: str, lesson_id: str, locale: str) -> str:
    return f"topics/{topic_id}/lessons/{lesson_id}/i18n/{locale}.json"


class ContentError(Exception):
    """Content is missing or malformed. `problems` lists every fault found."""

    def __init__(self, problems: list[str] | str) -> None:
        self.problems = [problems] if isinstance(problems, str) else problems
        super().__init__("; ".join(self.problems))


@dataclass(frozen=True, slots=True)
class ContentBundle:
    version: str
    course: Course
    topics: dict[str, Topic]
    lessons: dict[str, Lesson]
    lesson_topic: dict[str, str]
    messages: Messages
    glossaries: dict[str, Glossary]
    # Exactly the documents the bundle was built from.
    documents: Documents = field(default_factory=dict)


class DocumentSource(Protocol):
    def read(self, path: str) -> Any:
        """The parsed JSON of a document. Raises ContentError if it cannot be read."""
        ...


class FsDocuments:
    """Documents in a directory tree, as laid out in docs/content-authoring.md."""

    def __init__(self, root: Path, shared: Path | None = None) -> None:
        self._root = root
        # Where the glossaries are when they are not in `root`: see `fs_documents`.
        self._shared = shared

    def read(self, path: str) -> Any:
        base = self._shared if self._shared and path.startswith("glossary/") else self._root
        try:
            raw = (base / path).read_bytes()
        except OSError as exc:
            raise ContentError(f"{path}: cannot read file ({exc.strerror})") from exc
        try:
            return json.loads(raw)
        except ValueError as exc:
            raise ContentError(f"{path}: invalid JSON: {exc}") from exc


COURSES_DIR = "courses"


def course_directories(content_dir: Path) -> list[Path]:
    """The courses a release ships: `content_dir` itself, then `content_dir/courses/*`.

    The first is the official account's first course; the others follow in name order.
    """
    extra = content_dir / COURSES_DIR
    others = sorted(path for path in extra.iterdir() if path.is_dir()) if extra.is_dir() else []
    return [content_dir, *others]


def fs_documents(root: Path) -> FsDocuments:
    """Documents of a course directory. A course under `courses/` of a content directory
    has no glossaries of its own: it shares those of the content directory."""
    content_dir = root.parent.parent
    if root.parent.name == COURSES_DIR and (content_dir / "glossary").is_dir():
        return FsDocuments(root, shared=content_dir)
    return FsDocuments(root)


class MemoryDocuments:
    """Documents held in memory: what was read from the database, or a set about to be saved."""

    def __init__(self, documents: Documents) -> None:
        self._documents = documents

    def read(self, path: str) -> Any:
        try:
            return self._documents[path]
        except KeyError:
            raise ContentError(f"{path}: document is missing") from None


def content_version(documents: Documents) -> str:
    """A fingerprint of the documents: any change to any of them yields a new version."""
    digest = hashlib.sha256()
    for path in sorted(documents):
        digest.update(path.encode())
        digest.update(json.dumps(documents[path], sort_keys=True, ensure_ascii=False).encode())
    return digest.hexdigest()[:16]


class _Reader:
    """Reads documents through a source, remembering each one and validating its shape."""

    def __init__(self, source: DocumentSource) -> None:
        self._source = source
        self.documents: Documents = {}

    def json(self, path: str) -> Any:
        document = self._source.read(path)
        self.documents[path] = document
        return document

    def model[M: BaseModel](self, model: type[M], path: str) -> M:
        try:
            return model.model_validate(self.json(path))
        except ValidationError as exc:
            raise ContentError(
                [
                    f"{path}: {'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
                    for error in exc.errors()
                ]
            ) from exc

    def messages(self, paths: dict[str, str]) -> dict[str, dict[str, str]]:
        """Translations of one bundle: locale -> key -> text."""
        bundles: dict[str, dict[str, str]] = {}
        for locale, path in paths.items():
            data = self.json(path)
            if not isinstance(data, dict) or not all(
                isinstance(key, str) and isinstance(value, str) for key, value in data.items()
            ):
                raise ContentError(f"{path}: expected a flat object of strings")
            bundles[locale] = data
        return bundles


def load_bundle(source: DocumentSource) -> ContentBundle:
    """Read the course from its documents and validate every one against its schema."""
    reader = _Reader(source)
    course = reader.model(Course, COURSE_PATH)
    locales = course.locales
    messages: Messages = {
        "course": reader.messages({locale: course_i18n_path(locale) for locale in locales})
    }
    glossaries = {locale: reader.model(Glossary, glossary_path(locale)) for locale in locales}

    topics: dict[str, Topic] = {}
    lessons: dict[str, Lesson] = {}
    lesson_topic: dict[str, str] = {}
    for topic_id in course.topics:
        if topic_id in topics:
            raise ContentError(f"{COURSE_PATH}: topic {topic_id!r} is listed twice")
        topic = reader.model(Topic, topic_path(topic_id))
        _check_id(topic.id, topic_id, topic_path(topic_id))
        topics[topic_id] = topic
        messages[f"topic:{topic_id}"] = reader.messages(
            {locale: topic_i18n_path(topic_id, locale) for locale in locales}
        )
        for lesson_id in topic.lessons:
            if lesson_id in lessons:
                raise ContentError(f"lesson id {lesson_id!r} is used more than once in the course")
            lesson = reader.model(Lesson, lesson_path(topic_id, lesson_id))
            _check_id(lesson.id, lesson_id, lesson_path(topic_id, lesson_id))
            lessons[lesson_id] = lesson
            lesson_topic[lesson_id] = topic_id
            messages[f"lesson:{lesson_id}"] = reader.messages(
                {locale: lesson_i18n_path(topic_id, lesson_id, locale) for locale in locales}
            )

    return ContentBundle(
        version=content_version(reader.documents),
        course=course,
        topics=topics,
        lessons=lessons,
        lesson_topic=lesson_topic,
        messages=messages,
        glossaries=glossaries,
        documents=reader.documents,
    )


def _check_id(actual: str, expected: str, path: str) -> None:
    if actual != expected:
        raise ContentError(f"{path}: id {actual!r} must match its location {expected!r}")


class FsContentRepository:
    """The course as it lies in a directory: the seed of a release and what CI validates."""

    def __init__(self, root: Path) -> None:
        self._root = root

    def load(self) -> ContentBundle:
        return load_bundle(fs_documents(self._root))
