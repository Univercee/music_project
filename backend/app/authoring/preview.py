"""An exercise as a learner would be shown it, straight from the editor's form.

Nothing is saved and nothing needs to be: the draft of one item is turned into
the exercise the attempt engine would build from it, in one language. A
generator yields a few samples, so that the author sees the spread of what it
deals, not one lucky case.
"""

from __future__ import annotations

from random import Random
from typing import Any

from pydantic import ValidationError

from app.authoring.drafts import DraftError, from_draft
from app.authoring.schemas import ContentInvalid, PreviewItemOut, PreviewOut
from app.content.models import ItemSource
from app.content.validation import Problem
from app.exercises import registry
from app.music.pitch import MusicError

MAX_SAMPLES = 3


def _problems(error: ValidationError) -> list[Problem]:
    return [
        Problem(".".join(str(part) for part in issue["loc"]) or "item", issue["msg"])
        for issue in error.errors()
    ]


def preview_item(item: Any, locale: str, default_locale: str | None, seed: int) -> PreviewOut:
    """Build what a learner reading `locale` would get from this draft item."""
    locales = list(dict.fromkeys([locale, default_locale or locale]))
    try:
        document, texts = from_draft(item, locales)
        source = ItemSource.model_validate(document)
    except DraftError as exc:
        raise ContentInvalid([Problem("item", str(exc))]) from exc
    except ValidationError as exc:
        raise ContentInvalid(_problems(exc)) from exc

    def translate(key: str | None) -> str | None:
        if key is None:
            return None
        # As for a learner: the language asked for, else the main language of the content.
        return next((texts[code][key] for code in locales if key in texts.get(code, {})), None)

    try:
        if source.exercise is not None:
            specs = [source.exercise]
        else:
            assert source.generator is not None
            specs = registry.generate(source.generator, Random(seed))[:MAX_SAMPLES]
        return PreviewOut(
            items=[
                PreviewItemOut(
                    exercise=registry.to_public(spec, translate), solution=registry.solution(spec)
                )
                for spec in specs
            ]
        )
    except MusicError as exc:
        raise ContentInvalid([Problem("item", str(exc))]) from exc
