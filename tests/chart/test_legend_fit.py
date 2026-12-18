"""Choosing where legends cover the least data."""

from __future__ import annotations

import math

import pytest

from termseries.chart.legends import (
    CORNERS,
    INSET,
    LOCATIONS,
    Point,
    Rect,
    choose_spots,
    corner,
    explicit_spot,
    overlaps,
    spots,
)

CORNER: Rect = (0.0, 0.8, 0.2, 1.0)
MIDDLE: Rect = (0.0, 0.4, 0.2, 0.6)
BOTTOM: Rect = (0.0, 0.0, 0.2, 0.2)


def diagonal(count: int = 50) -> list[Point]:
    """A line from the bottom left to the top right."""
    return [(i / (count - 1), i / (count - 1)) for i in range(count)]


def test_prefers_the_empty_spot() -> None:
    # The line only crosses the bottom left; the corner and middle are free.
    assert choose_spots([diagonal()], [[BOTTOM, MIDDLE, CORNER]]) == [1]


def test_ties_go_to_the_first_candidate() -> None:
    assert choose_spots([diagonal()], [[CORNER, MIDDLE]]) == [0]


def test_none_when_every_spot_is_covered() -> None:
    zigzag = [(i / 49, float(i % 2)) for i in range(50)]
    assert choose_spots([zigzag], [[CORNER, MIDDLE, BOTTOM]]) is None


def test_one_covered_legend_rejects_both() -> None:
    on_the_line: Rect = (0.4, 0.4, 0.6, 0.6)
    assert choose_spots([diagonal()], [[CORNER], [MIDDLE]]) == [0, 0]
    assert choose_spots([diagonal()], [[CORNER], [on_the_line]]) is None


def test_a_segment_crossing_without_a_vertex_inside_counts() -> None:
    # Two points far apart, the box in between: only the segment touches it.
    line = [(0.0, 0.5), (1.0, 0.5)]
    assert choose_spots([line], [[(0.4, 0.4, 0.6, 0.6)]]) is None


def test_missing_values_break_the_line() -> None:
    line = [(0.0, 0.5), (0.4, math.nan), (0.6, 0.5), (1.0, 0.5)]
    assert choose_spots([line], [[(0.45, 0.4, 0.55, 0.6)]]) == [0]


def test_a_few_stray_crossings_are_tolerated() -> None:
    line = [(i / 999, 0.9 if i != 10 else 0.48) for i in range(1000)]
    # A brief dip just into the box: below the tolerance.
    assert choose_spots([line], [[(0.0, 0.0, 0.05, 0.5)]]) == [0]


def noisy_edge_chart() -> list[list[Point]]:
    """Rapid swings over the first fifth of the width, then a calm line."""
    swings = [(0.2 * i / 11, 0.05 + 0.9 * (i % 2)) for i in range(12)]
    calm = [(0.2 + 0.8 * i / 40, 0.5) for i in range(1, 41)]
    return [swings + calm]


def test_spots_stay_inside_the_plot_and_start_at_the_edge() -> None:
    for side in ("left", "right"):
        found = spots(side, 0.15, 0.2)
        assert all(0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1 for x0, y0, x1, y1 in found)
        first = found[0]
        assert first[3] == 1 - INSET  # the top corner comes first
        assert (first[0] == INSET) if side == "left" else (first[2] == 1 - INSET)


def test_a_legend_moves_inwards_past_noise_at_the_edge() -> None:
    candidates = [spots("left", 0.14, 0.12)]
    choice = choose_spots(noisy_edge_chart(), candidates)
    # Every spot along the edge is crossed; one further in is free.
    assert choice is not None
    assert candidates[0][choice[0]][0] > INSET + 0.08


def test_a_long_segment_counts_by_its_length() -> None:
    # One long flat segment through the left spots, against many short ones far away.
    flat = [(0.0, 0.5), (1.0, 0.5)]
    busy = [(0.5 + 0.004 * i, 0.1 + 0.05 * (i % 2)) for i in range(100)]
    candidates = [[(0.02, 0.4, 0.16, 0.6), (0.7, 0.8, 0.9, 0.95)]]
    assert choose_spots([flat, busy], candidates) == [1]


def test_every_location_is_known() -> None:
    assert set(CORNERS) < set(LOCATIONS) and {"auto", "below"} < set(LOCATIONS)


@pytest.mark.parametrize(
    "location,side,expected",
    [
        ("top", "left", "upper-left"),
        ("middle", "right", "center-right"),
        ("bottom", "right", "lower-right"),
        ("lower-left", "right", "lower-left"),  # a corner stays where it is
        ("auto", "left", None),
        ("below", "right", None),
    ],
)
def test_corner_names(location: str, side: str, expected: str | None) -> None:
    assert corner(location, side) == expected


def test_explicit_spots_sit_in_their_corner() -> None:
    assert explicit_spot("upper-left", 0.2, 0.1) == pytest.approx(
        (INSET, 1 - INSET - 0.1, INSET + 0.2, 1 - INSET)
    )
    assert explicit_spot("lower-right", 0.2, 0.1) == pytest.approx(
        (1 - INSET - 0.2, INSET, 1 - INSET, INSET + 0.1)
    )
    middle = explicit_spot("center-left", 0.2, 0.1)
    assert (middle[1] + middle[3]) / 2 == pytest.approx(0.5)


def test_an_explicit_spot_agrees_with_the_automatic_candidates() -> None:
    # The corner spot is the first automatic candidate on its side.
    assert explicit_spot("upper-right", 0.2, 0.1) == pytest.approx(
        spots("right", 0.2, 0.1)[0]
    )


def test_overlaps() -> None:
    assert overlaps((0, 0, 0.5, 0.5), (0.4, 0.4, 1, 1))
    assert not overlaps((0, 0, 0.5, 0.5), (0.5, 0.5, 1, 1))  # touching only


def test_forced_choices_never_give_up() -> None:
    zigzag = [(i / 49, float(i % 2)) for i in range(50)]
    assert choose_spots([zigzag], [[CORNER, MIDDLE]]) is None
    assert choose_spots([zigzag], [[CORNER, MIDDLE]], forced=True) == [0]
