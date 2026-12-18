"""Pick the spot of a plot where a legend covers the least data.

Everything here works in plot fractions: x and y run from 0 to 1 across the plot
area, y pointing up. A *spot* is the rectangle a legend would occupy there.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence

import numpy as np

Point = tuple[float, float]
Line = Sequence[Point] | np.ndarray
Rect = tuple[float, float, float, float]  # x0, y0, x1, y1

# Longer lines are thinned out; this keeps the scoring fast on minute data.
_MAX_SEGMENTS = 20_000
# Longest piece a segment is cut into, as a share of the plot (see _segments).
_PIECE = 0.01
_MAX_PIECES = 100
# A spot is good enough if at most this share of all segments crosses it.
TOLERANCE = 0.01
# Gap between a legend and the plot's edge, as a share of the plot.
INSET = 0.02
# Candidate positions of a legend along its side, from the edge inwards (as a
# share of the plot's width) and up the side (0 = bottom, 1 = top). Earlier
# entries win ties, so a legend prefers the edge and then the corners.
_DEPTHS = (0.0, 0.08, 0.16, 0.24)
_HEIGHTS = (1.0, 0.5, 0.0, 0.75, 0.25, 0.875, 0.625, 0.375, 0.125)


#: Values of ``--legend-loc`` and ``--right-legend-loc``. ``top``, ``middle`` and
#: ``bottom`` stay on the legend's own side of the plot.
CORNERS = (
    "upper-left",
    "upper-right",
    "center-left",
    "center-right",
    "lower-left",
    "lower-right",
)
LOCATIONS = ("auto", "below", "top", "middle", "bottom", *CORNERS)
_LEVELS = {"upper": 1.0, "center": 0.5, "lower": 0.0}
_HEIGHT_WORDS = {"top": "upper", "middle": "center", "bottom": "lower"}


def corner(location: str, side: str) -> str | None:
    """The corner a location names for the legend of *side*; ``None`` if not one.

    ``auto`` and ``below`` name no corner. ``top``, ``middle`` and ``bottom``
    become the corner of the legend's own side.
    """
    if location in _HEIGHT_WORDS:
        return f"{_HEIGHT_WORDS[location]}-{side}"
    return location if location in CORNERS else None


def explicit_spot(name: str, width: float, height: float) -> Rect:
    """The rectangle of a *width* × *height* legend in the corner *name*."""
    vertical, horizontal = name.split("-")
    x0 = INSET if horizontal == "left" else 1 - INSET - width
    y0 = INSET + _LEVELS[vertical] * max(0.0, 1 - 2 * INSET - height)
    return (x0, y0, x0 + width, y0 + height)


def overlaps(first: Rect, second: Rect) -> bool:
    """Whether two rectangles share any area."""
    return (
        first[0] < second[2]
        and second[0] < first[2]
        and first[1] < second[3]
        and second[1] < first[3]
    )


def spots(side: str, width: float, height: float) -> list[Rect]:
    """The places a *width* × *height* legend could sit on the left or right side."""
    found = []
    for depth in _DEPTHS:
        x0 = INSET + depth if side == "left" else 1 - INSET - depth - width
        for level in _HEIGHTS:
            y0 = INSET + level * max(0.0, 1 - 2 * INSET - height)
            found.append((x0, y0, x0 + width, y0 + height))
    return found


def _segments(lines: Iterable[Line]) -> tuple[np.ndarray, np.ndarray]:
    """Start and end points of consecutive finite pairs; a gap breaks the line."""
    starts, ends = [], []
    for points in lines:
        if len(points) < 2:
            continue
        array = np.asarray(points, dtype=float)
        pairs = np.isfinite(array).all(axis=1)
        keep = pairs[:-1] & pairs[1:]
        starts.append(array[:-1][keep])
        ends.append(array[1:][keep])
    if not starts:
        return np.empty((0, 2)), np.empty((0, 2))
    start, end = np.concatenate(starts), np.concatenate(ends)
    # Cut long segments into short pieces, so that a stretch between two sparse
    # points weighs as much as the same stretch drawn from many dense points.
    pieces = np.clip(np.ceil(np.hypot(*(end - start).T) / _PIECE), 1, _MAX_PIECES)
    pieces = pieces.astype(int)
    owner = np.repeat(np.arange(len(start)), pieces)
    index = np.arange(len(owner)) - np.repeat(np.cumsum(pieces) - pieces, pieces)
    delta = (end - start)[owner] / pieces[owner, None]
    start = start[owner] + delta * index[:, None]
    end = start + delta
    step = math.ceil(len(start) / _MAX_SEGMENTS)
    return start[::step], end[::step]


def _count_crossing(start: np.ndarray, end: np.ndarray, rect: Rect) -> int:
    """How many segments touch *rect* (Liang–Barsky clipping, all at once)."""
    x0, y0, x1, y1 = rect
    delta = end - start
    low = np.zeros(len(start))
    high = np.ones(len(start))
    inside = np.ones(len(start), dtype=bool)
    for step, distance in (
        (-delta[:, 0], start[:, 0] - x0),
        (delta[:, 0], x1 - start[:, 0]),
        (-delta[:, 1], start[:, 1] - y0),
        (delta[:, 1], y1 - start[:, 1]),
    ):
        parallel = step == 0
        inside &= ~(parallel & (distance < 0))
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = np.where(parallel, 0.0, distance / step)
        low = np.where(~parallel & (step < 0), np.maximum(low, ratio), low)
        high = np.where(~parallel & (step > 0), np.minimum(high, ratio), high)
    return int(np.count_nonzero(inside & (low <= high)))


def choose_spots(
    lines: Iterable[Line], candidates: Sequence[Sequence[Rect]], forced: bool = False
) -> list[int] | None:
    """Return the best candidate index for every legend, or ``None``.

    *candidates* holds the possible spots of each legend, most preferred first
    (ties go to the earlier one). ``None`` means some legend covers more than
    :data:`TOLERANCE` of the data wherever it goes, so none should sit inside.
    With *forced*, the least covered spot is returned anyway.
    """
    start, end = _segments(lines)
    allowed = int(TOLERANCE * len(start))
    chosen: list[int] = []
    for spots_of_legend in candidates:
        hits = [_count_crossing(start, end, spot) for spot in spots_of_legend]
        best = min(range(len(hits)), key=lambda i: (hits[i], i))
        if hits[best] > allowed and not forced:
            return None
        chosen.append(best)
    return chosen
