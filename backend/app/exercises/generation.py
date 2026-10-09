"""Shared helpers for seeded exercise generators."""

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction
from random import Random

from pydantic import Field

from app.core.schema import CamelModel
from app.music.notation import RhythmValue
from app.music.pitch import MusicError
from app.music.rhythm import measure_beats, parse_cell, total_beats

_MAX_TRIES = 200


class GeneratorBase(CamelModel):
    """Common part of every generator item: how many exercises to produce."""

    count: int = Field(default=1, ge=1, le=30)


def cell_values(cell: str) -> list[RhythmValue]:
    return [RhythmValue(dur=dur, dots=dots, rest=rest) for dur, dots, rest in parse_cell(cell)]


def palette_from_cells(cells: Sequence[str]) -> list[RhythmValue]:
    """Distinct values used by the cells, longest first."""
    values = {value for cell in cells for value in cell_values(cell)}
    return sorted(values, key=lambda v: (-total_beats([v]), v.rest))


def random_rhythm(
    rng: Random, *, time: str, measures: int, cells: Sequence[str]
) -> list[RhythmValue]:
    """Fill whole measures with randomly chosen cells.

    The result starts with a sounding value and has at least two of them, so it is
    a usable rhythm rather than a single long note.
    """
    size = measure_beats(time)
    parsed = {cell: cell_values(cell) for cell in cells}
    lengths = {cell: total_beats(values) for cell, values in parsed.items()}
    for _ in range(_MAX_TRIES):
        pattern: list[RhythmValue] = []
        for _ in range(measures):
            remaining = size
            while remaining > Fraction(0):
                fitting = [cell for cell in cells if lengths[cell] <= remaining]
                if not fitting:
                    break
                cell = rng.choice(fitting)
                pattern.extend(parsed[cell])
                remaining -= lengths[cell]
            if remaining != Fraction(0):
                break
        else:
            if not pattern[0].rest and sum(not v.rest for v in pattern) >= 2:
                return pattern
    raise MusicError(f"cells {list(cells)} cannot fill {measures} measure(s) of {time}")
