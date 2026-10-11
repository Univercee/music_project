"""Starting points for new content.

The editor never invents the shape of a lesson, block or exercise: it asks for a
template and lets the author change it. Keeping the templates here, next to the
models, means they are checked by the same validation as real content (see the
tests), so "Add" in the editor always inserts something valid.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.authoring.drafts import empty_text

Json = dict[str, Any]

_QUARTERS = [{"dur": "q"}, {"dur": "q"}, {"dur": "q"}, {"dur": "q"}]

# One ready-made exercise per type. `prompt` is left out where the default wording fits.
EXERCISES: dict[str, Json] = {
    "note-identify": {"type": "note-identify", "data": {"clef": "treble", "note": "G4"}},
    "note-place": {"type": "note-place", "data": {"clef": "treble", "note": "A4"}},
    "interval-build": {
        "type": "interval-build",
        "data": {"clef": "treble", "root": "D4", "interval": "M3", "direction": "up"},
    },
    "chord-build": {
        "type": "chord-build",
        "data": {"clef": "treble", "root": "C4", "quality": "maj", "input": "keyboard"},
    },
    "interval-ear": {
        "type": "interval-ear",
        "data": {
            "root": "C4",
            "interval": "P5",
            "mode": "melodic-asc",
            "options": ["M3", "P4", "P5"],
        },
    },
    "chord-ear": {
        "type": "chord-ear",
        "data": {"root": "C4", "quality": "min", "mode": "harmonic", "options": ["maj", "min"]},
    },
    "scale-ear": {
        "type": "scale-ear",
        "data": {"tonic": "C4", "scale": "major", "options": ["major", "natural-minor"]},
    },
    "melodic-dictation": {
        "type": "melodic-dictation",
        "data": {
            "tempo": 72,
            "score": {
                "clef": "treble",
                "time": "4/4",
                "measures": [[{"keys": [k], "dur": "q"} for k in ("C4", "D4", "E4", "C4")]],
            },
        },
    },
    "rhythm-tap": {"type": "rhythm-tap", "data": {"tempo": 72, "pattern": _QUARTERS}},
    "rhythm-dictation": {
        "type": "rhythm-dictation",
        "data": {"tempo": 72, "pattern": [{"dur": "q"}, {"dur": "8"}, {"dur": "8"}, {"dur": "h"}]},
    },
}

GENERATORS: dict[str, Json] = {
    "note-identify": {"type": "note-identify", "count": 4, "params": {"range": ["C4", "C5"]}},
    "note-place": {"type": "note-place", "count": 4, "params": {"range": ["C4", "C5"]}},
    "interval-build": {
        "type": "interval-build",
        "count": 4,
        "params": {"intervals": ["M2", "M3", "P5"], "rootRange": ["C4", "G4"]},
    },
    "chord-build": {
        "type": "chord-build",
        "count": 2,
        "params": {"qualities": ["maj", "min"], "rootRange": ["C4", "G4"], "input": "keyboard"},
    },
    "interval-ear": {
        "type": "interval-ear",
        "count": 5,
        "params": {"intervals": ["M2", "M3", "P5"], "rootRange": ["C4", "C5"]},
    },
    "chord-ear": {
        "type": "chord-ear",
        "count": 4,
        "params": {"qualities": ["maj", "min"], "rootRange": ["C4", "A4"]},
    },
    "scale-ear": {
        "type": "scale-ear",
        "count": 3,
        "params": {"scales": ["major", "natural-minor"], "rootRange": ["C4", "G4"]},
    },
    "melodic-dictation": {
        "type": "melodic-dictation",
        "count": 2,
        "params": {"key": "C", "measures": 1, "range": ["C4", "G4"], "maxLeap": 1},
    },
    "rhythm-tap": {
        "type": "rhythm-tap",
        "count": 3,
        "params": {"tempo": 72, "measures": 1, "cells": ["q", "8-8", "h"]},
    },
    "rhythm-dictation": {
        "type": "rhythm-dictation",
        "count": 2,
        "params": {"tempo": 72, "measures": 1, "cells": ["q", "8-8", "h"]},
    },
}

_SCALE_FRAGMENT: Json = {
    "clef": "treble",
    "measures": [[{"keys": [key], "dur": "q"} for key in ("C4", "D4", "E4", "F4", "G4")]],
}


def templates(locales: Sequence[str]) -> Json:
    """Every template, with translatable fields ready to be filled in each language."""

    def text() -> Json:
        return empty_text(locales)

    blocks: dict[str, Json] = {
        "markdown": {"type": "markdown", "text": text()},
        "callout": {"type": "callout", "variant": "tip", "text": text()},
        "notation": {
            "type": "notation",
            "playable": True,
            "tempo": 80,
            "caption": text(),
            "score": _SCALE_FRAGMENT,
        },
        "audio": {
            "type": "audio",
            "tempo": 80,
            "caption": text(),
            "sequence": [["C4"], ["E4"], ["C4", "E4"]],
        },
        "keyboard": {
            "type": "keyboard",
            "low": "C4",
            "high": "B4",
            "highlight": ["C4", "E4", "G4"],
            "labels": True,
            "caption": text(),
        },
    }
    # The one type whose question cannot be worded automatically.
    theory_choice: Json = {
        "type": "theory-choice",
        "prompt": text(),
        "data": {
            "options": [
                {"id": "h", "music": "duration:h"},
                {"id": "q", "music": "duration:q"},
                {"id": "e", "music": "duration:8"},
            ]
        },
        "solution": {"correct": ["q"]},
    }
    item: Json = {"generator": GENERATORS["note-identify"]}
    assessment: Json = {"passScore": 0.8, "feedback": "on_finish", "shuffle": True, "items": [item]}
    theory_step: Json = {
        "id": "step-1",
        "kind": "theory",
        "title": text(),
        "blocks": [blocks["markdown"]],
    }
    return {
        # New lessons and topics start hidden: learners see them once the author is done.
        "lesson": {
            "id": "",
            "title": text(),
            "description": text(),
            "estimatedMinutes": 50,
            "retired": True,
            "steps": [theory_step],
            "test": assessment,
        },
        "topic": {
            "id": "",
            "title": text(),
            "description": text(),
            "retired": True,
            "lessons": [],
            "check": {**assessment, "passScore": 0.7},
        },
        "theoryStep": theory_step,
        "practiceStep": {
            "id": "step-1",
            "kind": "practice",
            "title": text(),
            "generator": GENERATORS["note-identify"],
        },
        "item": item,
        "blocks": blocks,
        "exercises": {"theory-choice": theory_choice, **EXERCISES},
        "generators": GENERATORS,
    }
