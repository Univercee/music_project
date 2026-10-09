"""Checks that go beyond the schema. Run in CI through scripts/validate_content.py.

Schema validation catches malformed files. These checks catch content that is
well-formed but wrong: a missing translation, a term the glossary cannot render,
an exercise whose own solution does not pass, an id that silently disappeared.
"""

from __future__ import annotations

from collections.abc import Collection, Iterator
from dataclasses import dataclass
from random import Random
from typing import Any, Literal

from pydantic import BaseModel

from app.content.models import Glossary, ItemSource, Lesson, PracticeStep, Topic
from app.content.repository import ContentBundle
from app.core.schema import is_l10n_field
from app.exercises import registry
from app.exercises.types import ExerciseSpecModel
from app.music.harmony import CHORD_QUALITIES, SCALES
from app.music.pitch import MusicError
from app.music.rhythm import DURATIONS
from app.music.tokens import find_tokens, validate_token

GENERATOR_SEEDS = 20
_BASE_INTERVALS = (
    "P1", "m2", "M2", "m3", "M3", "P4", "A4", "d5", "P5", "m6", "M6", "m7", "M7", "P8",
)  # fmt: skip

Manifest = dict[str, Any]


def iter_l10n_keys(value: Any) -> Iterator[str]:
    """Every i18n key referenced anywhere inside a content model."""
    if isinstance(value, BaseModel):
        for name, field in type(value).model_fields.items():
            item = getattr(value, name)
            if isinstance(item, str) and is_l10n_field(field):
                yield item
            elif item is not None:
                yield from iter_l10n_keys(item)
    elif isinstance(value, list | tuple):
        for item in value:
            yield from iter_l10n_keys(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from iter_l10n_keys(item)


def _item_sources(owner: Lesson | Topic) -> Iterator[tuple[str, ItemSource]]:
    if isinstance(owner, Lesson):
        for step in owner.steps:
            if isinstance(step, PracticeStep):
                yield f"step {step.id}", step
        assessment, label = owner.test, "test"
    else:
        assessment, label = owner.check, "check"
    for index, item in enumerate(assessment.items):
        yield f"{label} item {index}", item


def _check_exercise(spec: ExerciseSpecModel, glossaries: dict[str, Glossary]) -> str | None:
    """An exercise must be presentable, every term it shows must be in the glossaries,
    and its own solution must earn full marks."""
    try:
        public = registry.to_public(spec, lambda key: key)
        grade = registry.grade(spec, registry.solution(spec))
    except (MusicError, ValueError) as exc:
        return f"cannot be built: {exc}"
    if grade.score != 1.0 or not grade.correct:
        return f"its own solution scores {grade.score:.2f}"
    tokens = [value for value in public.prompt.params.values() if ":" in value]
    tokens += [option.music for option in getattr(public.response, "options", []) if option.music]
    for token in tokens:
        if problem := next(_check_token("shown term", token, glossaries), None):
            return problem
    return None


def _check_items(
    where: str, owner: Lesson | Topic, glossaries: dict[str, Glossary]
) -> Iterator[str]:
    for label, source in _item_sources(owner):
        if source.exercise is not None:
            if problem := _check_exercise(source.exercise, glossaries):
                yield f"{where}, {label}: {problem}"
            continue
        if source.generator is None:
            continue
        for seed in range(GENERATOR_SEEDS):
            try:
                specs = registry.generate(source.generator, Random(seed))
            except (MusicError, ValueError) as exc:
                yield f"{where}, {label}: generator fails with seed {seed}: {exc}"
                break
            problems = [p for spec in specs if (p := _check_exercise(spec, glossaries))]
            if problems:
                yield f"{where}, {label}: generated exercise (seed {seed}) {problems[0]}"
                break


def _used_tokens(bundle: ContentBundle) -> Iterator[tuple[str, str]]:
    """(where, token) for every music token in texts and in choice options."""
    for bundle_id, locales in bundle.messages.items():
        for locale, texts in locales.items():
            for key, text in texts.items():
                for token in find_tokens(text):
                    yield f"{bundle_id} [{locale}] {key}", token


def _check_glossary(locale: str, glossary: Glossary) -> Iterator[str]:
    where = f"glossary [{locale}]"
    required = {
        "intervals": (glossary.intervals, _BASE_INTERVALS),
        "chords": (glossary.chords, CHORD_QUALITIES),
        "scales": (glossary.scales, SCALES),
        "durations": (glossary.durations, DURATIONS),
    }
    for section, (terms, names) in required.items():
        if missing := sorted(set(names) - set(terms)):
            yield f"{where}: {section} lacks {', '.join(missing)}"
    if glossary.default_naming not in glossary.notes:
        yield f"{where}: defaultNaming {glossary.default_naming!r} is not defined in notes"
    if "{note}" not in glossary.octave_pattern:
        yield f"{where}: octavePattern must contain {{note}}"
    if "{octave}" in glossary.octave_pattern and (
        missing := sorted({str(n) for n in range(1, 8)} - set(glossary.octaves))
    ):
        yield f"{where}: octaves lacks {', '.join(missing)}"


def _check_token(where: str, token: str, glossaries: dict[str, Glossary]) -> Iterator[str]:
    try:
        validate_token(token)
    except MusicError as exc:
        yield f"{where}: {exc}"
        return
    kind, value = token.split(":", 1)
    if kind == "interval":
        for locale, glossary in glossaries.items():
            if value not in glossary.intervals:
                yield f"{where}: glossary [{locale}] has no interval {value}"


def build_manifest(bundle: ContentBundle) -> Manifest:
    """Every id that saved progress refers to: topics and lessons.

    Steps are not among them. Progress keeps a position in a lesson, not a step id,
    and an attempt carries its own copy of the exercises, so the steps of a lesson
    can be rewritten freely, which is what the editor lets an author do.
    """
    return {"topics": sorted(bundle.topics), "lessons": sorted(bundle.lessons)}


def check_manifest(current: Manifest, locked: Manifest) -> list[str]:
    """Ids are immutable: nothing in the lock may disappear, and additions must be locked."""
    problems = [
        f"{kind} {name!r} was removed; set `retired` instead of deleting it"
        for kind, key in (("topic", "topics"), ("lesson", "lessons"))
        for name in sorted(set(locked.get(key, [])) - set(current[key]))
    ]
    if not problems and current != locked:
        problems.append("new ids are not in manifest.lock.json; rerun with --update-manifest")
    return problems


@dataclass(frozen=True, slots=True)
class Problem:
    """One fault in the content. Errors block a release or a save; warnings do not."""

    where: str
    message: str
    severity: Literal["error", "warning"] = "error"

    def __str__(self) -> str:
        return f"{self.where}: {self.message}"


def _problem(text: str, severity: Literal["error", "warning"] = "error") -> Problem:
    where, _, message = text.partition(": ")
    return Problem(where, message, severity)


def find_problems(
    bundle: ContentBundle,
    *,
    owners: Collection[str] | None = None,
    lenient_translations: bool = False,
) -> list[Problem]:
    """Everything wrong with loaded content.

    `owners` limits the per-document checks (translations, exercises) to the given
    bundle ids ("course", "topic:<id>", "lesson:<id>"), for when only those changed.

    With `lenient_translations`, a text missing in a language other than the default
    one is a warning: learners then see the default language. The editor uses this
    so that an author can save work before every translation is written.
    """
    problems: list[Problem] = []
    locales = bundle.course.locales
    default_locale = bundle.course.default_locale

    documents: dict[str, BaseModel] = {"course": bundle.course}
    documents |= {f"topic:{key}": topic for key, topic in bundle.topics.items()}
    documents |= {f"lesson:{key}": lesson for key, lesson in bundle.lessons.items()}
    checked = {key: doc for key, doc in documents.items() if owners is None or key in owners}

    for bundle_id, document in checked.items():
        referenced = set(iter_l10n_keys(document))
        for locale in locales:
            texts = bundle.messages[bundle_id][locale]
            lenient = lenient_translations and locale != default_locale
            gap: Literal["error", "warning"] = "warning" if lenient else "error"
            where = f"{bundle_id} [{locale}]"
            for key in sorted(referenced - set(texts)):
                problems.append(Problem(where, f"missing translation for {key!r}", gap))
            for key in sorted(set(texts) - referenced):
                problems.append(Problem(where, f"unused key {key!r}"))
            for key in sorted(k for k in referenced & set(texts) if not texts[k].strip()):
                problems.append(Problem(where, f"empty translation for {key!r}", gap))

    for locale, glossary in bundle.glossaries.items():
        problems.extend(map(_problem, _check_glossary(locale, glossary)))
    for where, token in _used_tokens(bundle):
        problems.extend(map(_problem, _check_token(where, token, bundle.glossaries)))

    for topic_id, topic in bundle.topics.items():
        visible = [lesson for lesson in topic.lessons if not bundle.lessons[lesson].retired]
        if not topic.retired and not visible:
            problems.append(
                Problem(f"topic:{topic_id}", "a topic shown to learners needs at least one lesson")
            )

    for bundle_id, document in checked.items():
        if isinstance(document, Lesson | Topic):
            problems.extend(map(_problem, _check_items(bundle_id, document, bundle.glossaries)))
    return problems


def validate_bundle(bundle: ContentBundle) -> list[str]:
    """All problems found in loaded content. Empty means the content is releasable."""
    return [str(problem) for problem in find_problems(bundle)]
