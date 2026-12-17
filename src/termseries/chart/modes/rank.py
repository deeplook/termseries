"""Cross-series competition ranks with alternating colors for shared segments."""

from __future__ import annotations

import math
from datetime import datetime, timedelta

from termseries.types import TimeSeries


def rank_series(
    data: dict[str, TimeSeries],
) -> dict[str, tuple[list[datetime], list[float], list[float]]]:
    """Rank available finite observations at exact shared timestamps.

    Higher values rank first (1, 1, 3 for a tie). Display coordinates equal exact ranks.
    No interpolation or forward
    fill is performed; absent observations become gaps on the union timeline.
    Last observations win when a series contains duplicate timestamps.
    """
    if len(data) < 2:
        raise ValueError("Rank mode requires at least two series.")
    points = {name: dict(series) for name, series in data.items()}
    times = sorted({dt for series in points.values() for dt in series})
    result: dict[str, tuple[list[datetime], list[float], list[float]]] = {
        name: (times, [], []) for name in data
    }
    comparisons = 0
    for dt in times:
        available = {
            name: series[dt]
            for name, series in points.items()
            if dt in series and math.isfinite(series[dt])
        }
        if len(available) >= 2:
            comparisons += 1
        for name in data:
            rank = lane = math.nan
            if name in available:
                value = available[name]
                rank = float(1 + sum(v > value for v in available.values()))
                lane = rank
            result[name][1].append(lane)
            result[name][2].append(rank)
    if not comparisons:
        raise ValueError("Rank mode requires overlapping finite observations.")
    return result


def rank_segments(
    ranked: dict[str, tuple[list[datetime], list[float], list[float]]],
    line_style: str = "linear",
    ties: str = "dashed",
) -> dict[str, list[tuple[datetime, float, datetime, float]]]:
    """Split shared line segments into alternating colored pieces.

    Six color cycles per shared segment ensure every owner is represented.
    Vertical transitions with identical endpoints share the same treatment.
    """
    if line_style not in ("linear", "step-pre", "step-post", "step-mid"):
        raise ValueError("Invalid rank line style.")
    if ties not in ("dashed", "curved"):
        raise ValueError("Rank ties must be dashed or curved.")
    shared: dict[tuple[datetime, float, datetime, float], list[str]] = {}
    for name, (times, _, ranks) in ranked.items():
        for i in range(len(times) - 1):
            left, right = ranks[i : i + 2]
            if not (math.isfinite(left) and math.isfinite(right)):
                continue
            start, end = times[i : i + 2]
            middle = start + (end - start) / 2
            vertices = {
                "linear": [(start, left), (end, right)],
                "step-post": [(start, left), (end, left), (end, right)],
                "step-pre": [(start, left), (start, right), (end, right)],
                "step-mid": [
                    (start, left),
                    (middle, left),
                    (middle, right),
                    (end, right),
                ],
            }[line_style]
            for (x1, y1), (x2, y2) in zip(vertices, vertices[1:], strict=False):
                if x1 == x2 and y1 == y2:
                    continue
                if x1 == x2 and y1 > y2:
                    y1, y2 = y2, y1
                owners = shared.setdefault((x1, y1, x2, y2), [])
                if name not in owners:
                    owners.append(name)
    # Split vertical paths at every endpoint at the same timestamp so partial
    # overlaps acquire their full owner set before dash/curve decoration.
    boundaries: dict[datetime, set[float]] = {}
    for start, low, end, high in shared:
        if start == end:
            boundaries.setdefault(start, set()).update((low, high))
    split: dict[tuple[datetime, float, datetime, float], list[str]] = {}
    for (start, low, end, high), owners in shared.items():
        cuts = (
            sorted(v for v in boundaries[start] if low <= v <= high)
            if start == end
            else []
        )
        parts = (
            [(start, a, end, b) for a, b in zip(cuts, cuts[1:], strict=False)]
            if cuts
            else [(start, low, end, high)]
        )
        for part in parts:
            part_owners = split.setdefault(part, [])
            part_owners.extend(owner for owner in owners if owner not in part_owners)
    shared = split
    result: dict[str, list[tuple[datetime, float, datetime, float]]] = {
        name: [] for name in ranked
    }
    for (start, low, end, high), owners in shared.items():
        if ties == "curved" and len(owners) > 1:
            for owner_index, owner in enumerate(owners):
                offset = 0.24 * (owner_index / (len(owners) - 1) - 0.5)
                vertices = []
                for step in range(25):
                    fraction = step / 24
                    bow = math.sin(math.pi * fraction) ** 2
                    x = start + (end - start) * fraction
                    y = low + (high - low) * fraction
                    if start != end:
                        y += offset * bow
                    else:
                        # Fan vertical shared transitions in time, preserving endpoints.
                        times = next(iter(ranked.values()))[0]
                        gaps = [
                            (b - a).total_seconds()
                            for a, b in zip(times, times[1:], strict=False)
                            if b > a
                        ]
                        x += timedelta(
                            seconds=(min(gaps) if gaps else 0) * offset * bow
                        )
                    vertices.append((x, y))
                for (x1, y1), (x2, y2) in zip(vertices, vertices[1:], strict=False):
                    result[owner].append((x1, y1, x2, y2))
            continue
        pieces = 1 if len(owners) == 1 else len(owners) * 6
        for i in range(pieces):
            result[owners[i % len(owners)]].append(
                (
                    start + (end - start) * (i / pieces),
                    low + (high - low) * (i / pieces),
                    start + (end - start) * ((i + 1) / pieces),
                    low + (high - low) * ((i + 1) / pieces),
                )
            )
    return result


def prepare_rank(
    data: dict[str, TimeSeries], line_style: str, ties: str, one: str
) -> tuple[
    dict[str, tuple[list[datetime], list[float], list[float]]],
    dict[str, list[tuple[datetime, float, datetime, float]]],
    tuple[float, float],
]:
    """Build rank coordinates, tie segments and limits in display order."""
    if one not in ("top", "bottom"):
        raise ValueError("Rank one must be top or bottom.")
    ranked = rank_series(data)
    limits = (0.6, len(data) + 0.4)
    return (
        ranked,
        rank_segments(ranked, line_style, ties),
        limits[::-1] if one == "top" else limits,
    )
