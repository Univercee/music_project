"""Properties every exercise type must hold, checked over many generated exercises."""

from __future__ import annotations

import json
from itertools import pairwise
from random import Random
from typing import Any

import pytest
from pydantic import TypeAdapter

from app.exercises import registry
from app.exercises.base import WrongAnswerKind
from app.exercises.schema import ChoiceAnswer, NotesAnswer, OnsetsAnswer, RhythmAnswer
from app.exercises.types import GeneratorSpec

GENERATORS: list[dict[str, Any]] = [
    {"type": "note-identify", "params": {"range": ["C4", "A5"]}},
    {
        "type": "note-identify",
        "params": {"clef": "bass", "accidentals": True, "range": ["G2", "C4"]},
    },
    {"type": "note-identify", "params": {"input": "keyboard"}},
    {"type": "note-place", "params": {"range": ["C4", "G5"]}},
    {"type": "note-place", "params": {"accidentals": True, "octave": "ignore"}},
    {"type": "interval-build", "params": {"intervals": ["m2", "M2", "m3", "M3", "P4", "P5"]}},
    {
        "type": "interval-build",
        "params": {"intervals": ["m3", "A4", "M6"], "direction": "down", "input": "keyboard"},
    },
    {"type": "chord-build", "params": {"qualities": ["maj", "min", "dim", "aug"]}},
    {"type": "chord-build", "params": {"qualities": ["dom7", "maj7"], "input": "keyboard"}},
    {
        "type": "interval-ear",
        "params": {
            "intervals": ["m3", "M3", "P5"],
            "mode": ["melodic-asc", "melodic-desc", "harmonic"],
        },
    },
    {
        "type": "chord-ear",
        "params": {"qualities": ["maj", "min"], "mode": ["harmonic", "arpeggio"]},
    },
    {"type": "scale-ear", "params": {"scales": ["major", "natural-minor", "harmonic-minor"]}},
    {"type": "melodic-dictation", "params": {}},
    {
        "type": "melodic-dictation",
        "params": {"key": "G", "measures": 2, "cells": ["q", "h", "8-8"], "range": ["D4", "G5"]},
    },
    {"type": "rhythm-tap", "params": {}},
    {"type": "rhythm-tap", "params": {"time": "3/4", "cells": ["q", "8-8", "q.-8", "qr"]}},
    {"type": "rhythm-dictation", "params": {"measures": 2}},
]

_generator_adapter: TypeAdapter[Any] = TypeAdapter(GeneratorSpec)


def identity(key: str | None) -> str | None:
    return key


def generated(config: dict[str, Any], seeds: int = 25) -> list[Any]:
    generator = _generator_adapter.validate_python({**config, "count": 4})
    return [spec for seed in range(seeds) for spec in registry.generate(generator, Random(seed))]


def test_every_type_with_a_generator_is_covered() -> None:
    with_generator = {
        name for name, plugin in registry.EXERCISE_TYPES.items() if plugin.generator_model
    }
    assert {config["type"] for config in GENERATORS} == with_generator


@pytest.mark.parametrize("config", GENERATORS, ids=lambda c: f"{c['type']}:{len(c['params'])}")
def test_solution_earns_full_marks(config: dict[str, Any]) -> None:
    for spec in generated(config):
        result = registry.grade(spec, registry.solution(spec))
        assert result.score == 1.0, spec
        assert result.correct


@pytest.mark.parametrize("config", GENERATORS, ids=lambda c: f"{c['type']}:{len(c['params'])}")
def test_spec_survives_a_snapshot_round_trip(config: dict[str, Any]) -> None:
    """Attempts store specs as JSON and grade from that copy."""
    for spec in generated(config, seeds=5):
        restored = registry.parse_spec(json.loads(json.dumps(registry.dump_spec(spec))))
        assert restored == spec


@pytest.mark.parametrize("config", GENERATORS, ids=lambda c: f"{c['type']}:{len(c['params'])}")
def test_public_projection_serialises(config: dict[str, Any]) -> None:
    for spec in generated(config, seeds=5):
        public = registry.to_public(spec, identity)
        payload = public.model_dump(mode="json", by_alias=True)
        assert payload["type"] == config["type"]
        assert "solution" not in json.dumps(payload)


def test_generation_is_deterministic_for_a_seed() -> None:
    for config in GENERATORS:
        generator = _generator_adapter.validate_python({**config, "count": 6})
        first = registry.generate(generator, Random(42))
        second = registry.generate(generator, Random(42))
        assert first == second


def test_generation_avoids_immediate_repeats() -> None:
    generator = _generator_adapter.validate_python(
        {"type": "interval-ear", "count": 20, "params": {"intervals": ["m3", "M3"]}}
    )
    specs = registry.generate(generator, Random(1))
    assert all(a != b for a, b in pairwise(specs))


def test_wrong_answer_kind_is_rejected() -> None:
    spec = registry.parse_spec({"type": "note-place", "data": {"note": "G4"}})
    with pytest.raises(WrongAnswerKind):
        registry.grade(spec, ChoiceAnswer(selected=["G"]))


def test_note_identify_grades_names() -> None:
    spec = registry.parse_spec({"type": "note-identify", "data": {"note": "F#4"}})
    public = registry.to_public(spec, identity)
    assert [o.id for o in public.response.options][:4] == ["C#", "D#", "E#", "F#"]  # type: ignore[union-attr]
    assert registry.grade(spec, ChoiceAnswer(selected=["F#"])).correct
    assert not registry.grade(spec, ChoiceAnswer(selected=["G#"])).correct


def test_note_place_octave_policy() -> None:
    strict = registry.parse_spec({"type": "note-place", "data": {"note": "G4"}})
    loose = registry.parse_spec(
        {"type": "note-place", "data": {"note": "G4"}, "grading": {"octave": "ignore"}}
    )
    answer = NotesAnswer(notes=["G5"])
    assert not registry.grade(strict, answer).correct
    assert registry.grade(loose, answer).correct
    assert registry.to_public(strict, identity).prompt.params == {"note": "note:G4"}
    assert registry.to_public(loose, identity).prompt.params == {"note": "note:G"}


def test_interval_build_spelling_depends_on_input() -> None:
    data = {"root": "A4", "interval": "M3"}
    on_staff = registry.parse_spec({"type": "interval-build", "data": data})
    on_keys = registry.parse_spec({"type": "interval-build", "data": {**data, "input": "keyboard"}})
    enharmonic = NotesAnswer(notes=["Db5"])
    assert registry.grade(on_staff, NotesAnswer(notes=["C#5"])).correct
    assert not registry.grade(on_staff, enharmonic).correct
    assert registry.grade(on_keys, enharmonic).correct


def test_chord_build_gives_partial_credit_and_assumes_the_root() -> None:
    spec = registry.parse_spec({"type": "chord-build", "data": {"root": "C4", "quality": "maj"}})
    assert registry.grade(spec, NotesAnswer(notes=["E4", "G4"])).correct
    partial = registry.grade(spec, NotesAnswer(notes=["C4", "Eb4", "G4"]))
    assert not partial.correct
    assert 0 < partial.score < 1


def test_interval_ear_does_not_name_the_interval() -> None:
    spec = registry.parse_spec(
        {
            "type": "interval-ear",
            "data": {"root": "C4", "interval": "P5", "options": ["P4", "P5"], "mode": "harmonic"},
        }
    )
    public = registry.to_public(spec, identity).model_dump(mode="json", by_alias=True)
    assert public["stimuli"][0]["audio"]["events"] == [
        {"notes": ["C4", "G4"], "at": 0.0, "dur": 2.0}
    ]
    assert "interval" not in json.dumps(public["stimuli"])
    assert registry.grade(spec, ChoiceAnswer(selected=["P5"])).correct


def test_melodic_dictation_scores_per_note() -> None:
    notes = [{"keys": [k], "dur": "q"} for k in ["C4", "D4", "E4", "C4"]]
    spec = registry.parse_spec(
        {"type": "melodic-dictation", "data": {"score": {"time": "4/4", "measures": [notes]}}}
    )
    public = registry.to_public(spec, identity)
    assert public.response.fixed == ["C4"]  # type: ignore[union-attr]
    result = registry.grade(spec, NotesAnswer(notes=["C4", "D4", "F4", "C4"]))
    assert result.details["marks"] == [True, True, False, True]
    assert result.score == pytest.approx(2 / 3)
    assert not result.correct


def test_rhythm_tap_passes_at_the_threshold() -> None:
    pattern = [{"dur": "q"}] * 4
    spec = registry.parse_spec({"type": "rhythm-tap", "data": {"tempo": 60, "pattern": pattern}})
    assert registry.solution(spec) == OnsetsAnswer(onsets_ms=[0, 1000, 2000, 3000])
    close = registry.grade(spec, OnsetsAnswer(onsets_ms=[40, 1010, 1950, 3100]))
    assert close.correct
    assert close.details["deviationsMs"] == [40.0, 10.0, -50.0, 100.0]
    assert not registry.grade(spec, OnsetsAnswer(onsets_ms=[0, 1000])).correct


def test_rhythm_dictation_offers_the_palette_longest_first() -> None:
    pattern = [{"dur": "8"}, {"dur": "8"}, {"dur": "q"}, {"dur": "h"}]
    spec = registry.parse_spec({"type": "rhythm-dictation", "data": {"pattern": pattern}})
    public = registry.to_public(spec, identity)
    assert [v.dur for v in public.response.palette] == ["h", "q", "8"]  # type: ignore[union-attr]
    assert registry.grade(spec, registry.solution(spec)).correct
    wrong = RhythmAnswer.model_validate({"pattern": [{"dur": "q"}, {"dur": "q"}, {"dur": "h"}]})
    assert not registry.grade(spec, wrong).correct


def test_theory_choice_validates_its_solution() -> None:
    base = {
        "type": "theory-choice",
        "prompt": "q1",
        "data": {"options": [{"id": "a", "text": "a"}, {"id": "b", "music": "duration:q"}]},
    }
    spec = registry.parse_spec({**base, "solution": {"correct": ["b"]}})
    public = registry.to_public(spec, lambda key: f"<{key}>" if key else None)
    assert public.prompt.text == "<q1>"
    assert public.response.options[0].text == "<a>"  # type: ignore[union-attr]
    with pytest.raises(ValueError, match="unknown option"):
        registry.parse_spec({**base, "solution": {"correct": ["z"]}})
    with pytest.raises(ValueError, match="exactly one"):
        registry.parse_spec({**base, "solution": {"correct": ["a", "b"]}})
