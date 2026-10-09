import pytest

from app.exercises.graders import (
    grade_choice,
    grade_note_sequence,
    grade_onsets,
    grade_pitch_set,
    grade_rhythm_sequence,
    match_onsets,
)
from app.music.notation import RhythmValue
from app.music.pitch import Pitch


def p(*texts: str) -> list[Pitch]:
    return [Pitch.parse(text) for text in texts]


def r(*tokens: str) -> list[RhythmValue]:
    return [RhythmValue(dur=t.rstrip("r"), rest=t.endswith("r")) for t in tokens]  # type: ignore[arg-type]


def test_choice_is_all_or_nothing() -> None:
    assert grade_choice(["a", "b"], ["b", "a"]) == 1.0
    assert grade_choice(["a", "b"], ["a"]) == 0.0
    assert grade_choice(["a"], ["a", "b"]) == 0.0


def test_pitch_set_spelling_policy() -> None:
    assert grade_pitch_set(p("C#4"), p("Db4")) == 0.0
    assert grade_pitch_set(p("C#4"), p("Db4"), enharmonic="equivalent") == 1.0


def test_pitch_set_octave_policy() -> None:
    assert grade_pitch_set(p("G4"), p("G5")) == 0.0
    assert grade_pitch_set(p("G4"), p("G5"), octave="ignore") == 1.0
    assert grade_pitch_set(p("G4"), p("F##3"), enharmonic="equivalent", octave="ignore") == 1.0


def test_pitch_set_partial_credit_and_order() -> None:
    assert grade_pitch_set(p("C4", "E4", "G4"), p("G4", "C4", "E4")) == 1.0
    assert grade_pitch_set(p("C4", "E4", "G4"), p("C4", "Eb4", "G4")) == pytest.approx(0.5)


def test_note_sequence_marks_each_position() -> None:
    score, marks = grade_note_sequence(p("C4", "D4", "E4", "C4"), p("C4", "E4", "E4", "C4"))
    assert marks == [True, False, True, True]
    assert score == pytest.approx(0.75)


def test_note_sequence_skips_given_notes_and_penalises_length() -> None:
    expected = p("C4", "D4", "E4")
    score, _ = grade_note_sequence(expected, p("C4", "D4", "F4"), skip=1)
    assert score == pytest.approx(0.5)  # the given first note earns nothing
    assert grade_note_sequence(expected, p("C4", "D4"))[0] == pytest.approx(2 / 3)
    assert grade_note_sequence(expected, p("C4", "D4", "E4", "F4"))[0] == pytest.approx(0.75)


def test_onsets_within_tolerance() -> None:
    expected = [0.0, 500.0, 1000.0, 1500.0]
    score, deviations = grade_onsets(expected, [20, 470, 1090, 1700], tolerance_ms=100)
    assert deviations == [20.0, -30.0, 90.0, None]
    assert score == pytest.approx(0.75)


def test_onsets_penalise_extra_taps() -> None:
    expected = [0.0, 500.0]
    assert grade_onsets(expected, [0, 250, 500, 750], tolerance_ms=100)[0] == pytest.approx(0.5)
    assert grade_onsets(expected, [], tolerance_ms=100)[0] == 0.0


def test_onsets_each_tap_is_used_once() -> None:
    # One tap between two close onsets may only satisfy one of them.
    assert match_onsets([0.0, 100.0], [50.0], tolerance_ms=80).count(None) == 1


def test_rhythm_compares_what_is_heard() -> None:
    assert grade_rhythm_sequence(r("q", "q", "h"), r("q", "q", "h")) == 1.0
    # A quarter and an eighth followed by an eighth rest clap identically.
    assert grade_rhythm_sequence(r("q", "q"), r("8", "8r", "q")) == 1.0
    assert grade_rhythm_sequence(r("q", "q", "h"), r("q", "8", "8", "h")) == pytest.approx(0.8)
    assert grade_rhythm_sequence(r("q", "q"), r("q")) < 1.0
    assert grade_rhythm_sequence(r("q", "q"), []) == 0.0
