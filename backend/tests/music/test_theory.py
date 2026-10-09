from fractions import Fraction
from typing import get_args

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.music.harmony import (
    CHORD_QUALITIES,
    SCALES,
    build_chord,
    build_scale,
    diatonic_range,
    key_alterations,
)
from app.music.interval import Interval, interval_between, transpose
from app.music.notation import ChordQuality, RhythmValue, ScaleKind, Score
from app.music.pitch import (
    LETTERS,
    MusicError,
    Pitch,
    PitchClass,
    chromatic_range,
    natural_range,
)
from app.music.rhythm import (
    beat_length,
    beats_to_ms,
    duration_beats,
    measure_beats,
    onset_positions,
    parse_cell,
    split_measures,
    total_beats,
)
from app.music.tokens import find_tokens, validate_token

pitches = st.builds(
    Pitch,
    letter=st.sampled_from(LETTERS),
    alter=st.integers(-1, 1),
    octave=st.integers(2, 6),
)
intervals = st.sampled_from(
    ["P1", "m2", "M2", "m3", "M3", "P4", "A4", "d5", "P5", "m6", "M6", "m7", "M7", "P8"]
).map(Interval.parse)


def names(pitch_list: list[Pitch]) -> list[str]:
    return [str(p) for p in pitch_list]


# ------------------------------------------------------------------------- pitch


@pytest.mark.parametrize(
    ("text", "midi"),
    [("C4", 60), ("A4", 69), ("C#4", 61), ("Db4", 61), ("B#3", 60), ("Cb4", 59), ("F##2", 43)],
)
def test_midi_numbers(text: str, midi: int) -> None:
    assert Pitch.parse(text).midi == midi


@pytest.mark.parametrize("text", ["H4", "C", "c4", "C#b4", "C10", "", "C###4"])
def test_rejects_malformed_pitches(text: str) -> None:
    with pytest.raises(MusicError):
        Pitch.parse(text)


@given(pitches)
def test_pitch_text_round_trip(pitch: Pitch) -> None:
    assert Pitch.parse(str(pitch)) == pitch


@given(st.integers(24, 100))
def test_from_midi_round_trip(midi: int) -> None:
    assert Pitch.from_midi(midi).midi == midi


def test_pitch_class_chroma_ignores_spelling() -> None:
    assert PitchClass.parse("C#").chroma == PitchClass.parse("Db").chroma == 1
    assert PitchClass.parse("B#").chroma == 0


def test_ranges() -> None:
    low, high = Pitch.parse("B3"), Pitch.parse("D4")
    assert names(natural_range(low, high)) == ["B3", "C4", "D4"]
    assert names(chromatic_range(low, high)) == ["B3", "C4", "C#4", "D4"]
    with pytest.raises(MusicError):
        natural_range(high, low)


# ---------------------------------------------------------------------- interval


@pytest.mark.parametrize(
    ("root", "interval", "expected"),
    [
        ("C4", "M3", "E4"),
        ("A4", "M3", "C#5"),  # spelled as a third, not as Db
        ("D4", "m3", "F4"),
        ("F4", "A4", "B4"),
        ("B3", "d5", "F4"),
        ("Bb3", "P5", "F4"),
        ("E4", "m2", "F4"),
        ("C4", "P8", "C5"),
        ("C4", "M9", "D5"),
        ("G#4", "M3", "B#4"),
    ],
)
def test_transpose_up_keeps_spelling(root: str, interval: str, expected: str) -> None:
    assert str(transpose(Pitch.parse(root), Interval.parse(interval))) == expected


def test_transpose_down() -> None:
    assert str(transpose(Pitch.parse("C4"), Interval.parse("m3"), -1)) == "A3"
    assert str(transpose(Pitch.parse("F4"), Interval.parse("P5"), -1)) == "Bb3"


@pytest.mark.parametrize("text", ["M5", "P3", "m4", "X2", "d1", "P0", "M16"])
def test_rejects_impossible_intervals(text: str) -> None:
    with pytest.raises(MusicError):
        Interval.parse(text)


def test_semitones() -> None:
    sizes = {"P1": 0, "m2": 1, "M3": 4, "P4": 5, "A4": 6, "d5": 6, "P5": 7, "M7": 11, "P8": 12}
    assert {name: Interval.parse(name).semitones for name in sizes} == sizes


@given(pitches, intervals)
def test_transposing_up_then_down_returns_to_the_start(pitch: Pitch, interval: Interval) -> None:
    try:
        up = transpose(pitch, interval)
    except MusicError:
        return  # would need a triple accidental
    assert transpose(up, interval, -1) == pitch


@given(pitches, intervals)
def test_interval_between_inverts_transpose(pitch: Pitch, interval: Interval) -> None:
    try:
        up = transpose(pitch, interval)
    except MusicError:
        return
    assert interval_between(pitch, up) == interval
    assert interval_between(up, pitch) == interval


# ----------------------------------------------------------------------- harmony


def test_literals_cover_the_tables() -> None:
    assert set(get_args(ChordQuality)) == set(CHORD_QUALITIES)
    assert set(get_args(ScaleKind)) == set(SCALES)


@pytest.mark.parametrize(
    ("root", "quality", "expected"),
    [
        ("C4", "maj", ["C4", "E4", "G4"]),
        ("A3", "min", ["A3", "C4", "E4"]),
        ("B3", "dim", ["B3", "D4", "F4"]),
        ("C4", "aug", ["C4", "E4", "G#4"]),
        ("G3", "dom7", ["G3", "B3", "D4", "F4"]),
        ("Eb4", "maj", ["Eb4", "G4", "Bb4"]),
    ],
)
def test_chords(root: str, quality: str, expected: list[str]) -> None:
    assert names(build_chord(Pitch.parse(root), quality)) == expected


def test_chord_inversions() -> None:
    root = Pitch.parse("C4")
    assert names(build_chord(root, "maj", 1)) == ["E4", "G4", "C5"]
    assert names(build_chord(root, "maj", 2)) == ["G4", "C5", "E5"]
    with pytest.raises(MusicError):
        build_chord(root, "maj", 3)


def test_scales() -> None:
    assert names(build_scale(Pitch.parse("G4"), "major")) == [
        "G4", "A4", "B4", "C5", "D5", "E5", "F#5", "G5",
    ]  # fmt: skip
    assert names(build_scale(Pitch.parse("A3"), "harmonic-minor", with_octave=False)) == [
        "A3", "B3", "C4", "D4", "E4", "F4", "G#4",
    ]  # fmt: skip


def test_key_signatures() -> None:
    assert key_alterations("C") == dict.fromkeys(LETTERS, 0)
    assert {k: v for k, v in key_alterations("D").items() if v} == {"F": 1, "C": 1}
    assert {k: v for k, v in key_alterations("Bb").items() if v} == {"B": -1, "E": -1}
    assert {k: v for k, v in key_alterations("Em").items() if v} == {"F": 1}
    assert names(diatonic_range("G", Pitch.parse("E4"), Pitch.parse("G4"))) == ["E4", "F#4", "G4"]


# ------------------------------------------------------------------------ rhythm


def test_durations() -> None:
    assert duration_beats("q") == 1
    assert duration_beats("q", 1) == Fraction(3, 2)
    assert duration_beats("h", 2) == Fraction(7, 2)
    assert measure_beats("3/4") == 3
    assert measure_beats("6/8") == 3
    assert beat_length("6/8") == Fraction(1, 2)


def test_onsets_skip_rests() -> None:
    pattern = [RhythmValue(dur="q"), RhythmValue(dur="q", rest=True), RhythmValue(dur="h")]
    assert onset_positions(pattern) == [0, 2]
    assert total_beats(pattern) == 4
    assert beats_to_ms(2, 120) == 1000


def test_split_measures() -> None:
    quarter, half = RhythmValue(dur="q"), RhythmValue(dur="h")
    assert split_measures([quarter] * 4 + [half, half], "4/4") == [[quarter] * 4, [half, half]]
    with pytest.raises(MusicError):
        split_measures([quarter] * 3, "4/4")  # incomplete measure
    with pytest.raises(MusicError):
        split_measures([quarter, quarter, quarter, half, quarter], "4/4")  # crosses the bar line


def test_parse_cell() -> None:
    assert parse_cell("q.-8") == [("q", 1, False), ("8", 0, False)]
    assert parse_cell("qr") == [("q", 0, True)]
    with pytest.raises(MusicError):
        parse_cell("q--8")


# ---------------------------------------------------------------- score and tokens


def test_score_checks_measure_length() -> None:
    Score.model_validate(
        {"time": "3/4", "measures": [[{"keys": ["C4"], "dur": "h"}, {"rest": True, "dur": "q"}]]}
    )
    with pytest.raises(ValueError, match="does not add up"):
        Score.model_validate({"time": "4/4", "measures": [[{"keys": ["C4"], "dur": "h"}]]})
    with pytest.raises(ValueError, match="needs keys"):
        Score.model_validate({"measures": [[{"dur": "q"}]]})


def test_tokens() -> None:
    for token in ["note:C4", "note:Bb", "interval:m3", "chord:dom7", "scale:major", "duration:16"]:
        assert validate_token(token) == token
    for token in ["note:H4", "interval:M5", "chord:sus9", "scale:blues", "duration:32", "x:1"]:
        with pytest.raises(MusicError):
            validate_token(token)
    assert find_tokens("Play {{note:C4}} then a {{ interval:P5 }} up.") == [
        "note:C4",
        "interval:P5",
    ]
