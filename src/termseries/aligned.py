"""Event-relative elapsed-time coordinates shared by both renderers."""

from __future__ import annotations

import math
from datetime import datetime, timezone

from termseries.types import TimeSeries


def align_series(
    data: dict[str, TimeSeries],
    events: dict[str, datetime] | None = None,
    values: str = "indexed",
) -> dict[str, tuple[list[float], list[float]]]:
    """Align in elapsed UTC days; omitted events use first finite observations.

    Explicit mappings must cover all series. Indexing uses the first finite
    observation at or after the event, retaining negative elapsed coordinates.
    """
    if values not in ("raw", "indexed"):
        raise ValueError("Aligned values must be raw or indexed.")
    if events and events.keys() != data.keys():
        raise ValueError("--align must specify exactly every series name.")
    result = {}
    for name, points in data.items():
        ordered = sorted(points)
        finite = [(dt, v) for dt, v in ordered if math.isfinite(v)]
        if not finite:
            raise ValueError(f"No finite observations for {name}.")
        event = events[name] if events else finite[0][0]
        if event.tzinfo is None:
            raise ValueError("Alignment timestamps must include a timezone.")
        baseline = 1.0
        if values == "indexed":
            candidates = [v for dt, v in finite if dt >= event]
            if not candidates or candidates[0] == 0:
                raise ValueError(
                    f"No nonzero indexing baseline at or after event for {name}."
                )
            baseline = candidates[0]
        result[name] = (
            [
                (
                    dt.astimezone(timezone.utc) - event.astimezone(timezone.utc)
                ).total_seconds()
                / 86400
                for dt, _ in ordered
            ],
            [v / baseline * 100 if values == "indexed" else v for _, v in ordered],
        )
    if not result:
        raise ValueError("No data series provided.")
    return result


def elapsed_unit(
    aligned: dict[str, tuple[list[float], list[float]]],
) -> tuple[str, float]:
    """Choose one display unit for the full elapsed range, including day zero.

    Return the plural label and days per unit. Months and years use the
    Gregorian average year of 365.2425 days, preserving a linear elapsed axis.
    """
    coordinates = [x for xs, _ in aligned.values() for x in xs]
    span = max([0.0, *coordinates]) - min([0.0, *coordinates])
    for threshold, label, days in (
        (2 * 365.2425, "Years", 365.2425),
        (60, "Months", 365.2425 / 12),
        (14, "Weeks", 7),
        (2, "Days", 1),
        (2 / 24, "Hours", 1 / 24),
        (2 / 1440, "Minutes", 1 / 1440),
    ):
        if span >= threshold:
            return label, days
    return "Seconds", 1 / 86400


def alignment_labels(
    data: dict[str, TimeSeries],
    events: dict[str, datetime] | None,
    values: str,
) -> dict[str, str]:
    """Describe actual event and indexing observations in UTC."""
    labels = {}
    for name, points in data.items():
        finite = sorted((dt, v) for dt, v in points if math.isfinite(v))
        event = events[name] if events else finite[0][0]
        description = f"event {event.astimezone(timezone.utc).isoformat()}"
        if values == "indexed":
            baseline = next(dt for dt, _ in finite if dt >= event)
            description += f"; baseline {baseline.astimezone(timezone.utc).isoformat()}"
        labels[name] = description
    return labels


def prepare_aligned(
    data: dict[str, TimeSeries],
    events: dict[str, datetime] | None,
    values: str,
    unit: str,
) -> tuple[dict[str, tuple[list[float], list[float]]], str, str]:
    """Convert elapsed days to a common display unit for all series."""
    aligned = align_series(data, events, values)
    label, days_per_unit = elapsed_unit(aligned)
    scaled = {
        name: ([day / days_per_unit for day in elapsed], observations)
        for name, (elapsed, observations) in aligned.items()
    }
    return scaled, label, "Index (baseline = 100)" if values == "indexed" else unit
