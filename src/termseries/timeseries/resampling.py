"""Reduce a series into fixed UTC buckets."""

from __future__ import annotations

import math
from collections.abc import Callable
from datetime import datetime, timezone
from statistics import median

from termseries.timeseries.periods import parse_user_period
from termseries.types import TimeSeries

AGGREGATES: dict[str, Callable[[list[float]], float]] = {
    "mean": lambda values: sum(values) / len(values),
    "median": median,
    "min": min,
    "max": max,
    "sum": sum,
    "count": lambda values: float(len(values)),
    "first": lambda values: values[0],
    "last": lambda values: values[-1],
}


def resample_series(
    series: TimeSeries, interval: str, aggregate: str = "mean"
) -> TimeSeries:
    """Reduce a series into fixed UTC buckets.

    *interval* uses duration syntax (for example ``"1m"`` or ``"1h"``).
    Buckets are aligned to the Unix epoch and represented by their starting
    timestamp. ``aggregate`` must be one of :data:`AGGREGATES`.
    """
    try:
        width = parse_user_period(interval)
    except ValueError as exc:
        raise ValueError(f"Invalid resample interval {interval!r}: {exc}") from exc
    if interval in {"max", "auto", "ytd", "mtd", "wtd", "dtd", "htd"} or (
        width is None or width.total_seconds() <= 0
    ):
        raise ValueError(
            f"Resample interval must be a positive duration, got {interval!r}."
        )
    try:
        reducer = AGGREGATES[aggregate]
    except KeyError as exc:
        choices = ", ".join(AGGREGATES)
        raise ValueError(
            f"Unknown aggregate {aggregate!r}; choose one of: {choices}."
        ) from exc

    width_seconds = width.total_seconds()
    buckets: dict[int, list[float]] = {}
    for timestamp, value in series:
        bucket = math.floor(timestamp.timestamp() / width_seconds)
        buckets.setdefault(bucket, []).append(value)

    return [
        (
            datetime.fromtimestamp(bucket * width_seconds, tz=timezone.utc),
            reducer(values),
        )
        for bucket, values in sorted(buckets.items())
    ]
