"""Relate stored series to each other in numbers."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import combinations
from statistics import fmean, median, pstdev

from termseries.service.fetching import _stamp
from termseries.service.store import Store, select
from termseries.timeseries.resampling import resample_series
from termseries.types import TimeSeries

_MINIMUM = 3
_MAXIMUM = 10


@dataclass(frozen=True)
class RatioReport:
    last: float
    mean: float
    min: float
    max: float


@dataclass(frozen=True)
class SpreadReport:
    last: float
    mean: float
    std: float


@dataclass(frozen=True)
class PairReport:
    """The relation of *first* to *second*. Undefined numbers are null."""

    first: str
    second: str
    correlation: float | None
    correlation_of_changes: float | None
    changes: str
    ratio: RatioReport | None
    spread: SpreadReport
    notes: list[str]


@dataclass(frozen=True)
class CompareResult:
    start: str
    end: str
    resample: str
    observations: int
    pairs: list[PairReport]


def compare(
    store: Store,
    references: Sequence[str],
    *,
    series: Sequence[str] | None = None,
    resample: str | None = None,
) -> CompareResult:
    """Align the series in time and compare every pair. Never fetches."""
    chosen = select(store, references, series)
    names = list(chosen.series)
    if not 2 <= len(names) <= _MAXIMUM:
        raise ValueError(
            f"compare needs 2 to {_MAXIMUM} series, not {len(names)}. "
            "Pick some with series."
        )
    width = resample or common_width(list(chosen.series.values()))
    buckets = {
        name: dict(resample_series(points, width, "last"))
        for name, points in chosen.series.items()
    }
    shared = sorted(set.intersection(*(set(bucket) for bucket in buckets.values())))
    if not shared:
        raise ValueError(
            f"The series share no observations in buckets of {width}. Fetch the same "
            "period for each, or use a longer resample."
        )
    values = {name: [buckets[name][stamp] for stamp in shared] for name in names}
    return CompareResult(
        start=_stamp(shared[0]),
        end=_stamp(shared[-1]),
        resample=width,
        observations=len(shared),
        pairs=[
            _pair(a, b, values[a], values[b], chosen.units[a], chosen.units[b])
            for a, b in combinations(names, 2)
        ],
    )


def common_width(series: Sequence[TimeSeries]) -> str:
    """The coarsest typical spacing, so that no series leaves empty buckets."""
    spacings = []
    for points in series:
        stamps = [stamp for stamp, _ in points]
        gaps = [
            (b - a).total_seconds() for a, b in zip(stamps, stamps[1:], strict=False)
        ]
        if gaps:
            spacings.append(median(gaps))
    minutes = max(1, math.ceil(max(spacings, default=60) / 60))
    for size, unit in ((1440, "d"), (60, "h")):
        if minutes % size == 0:
            return f"{minutes // size}{unit}"
    return f"{minutes}m"


def correlate(a: Sequence[float], b: Sequence[float]) -> float | None:
    """Pearson's correlation, or ``None`` where it is undefined."""
    if len(a) < _MINIMUM:
        return None
    mean_a, mean_b = fmean(a), fmean(b)
    off_a, off_b = [x - mean_a for x in a], [y - mean_b for y in b]
    size_a, size_b = math.hypot(*off_a), math.hypot(*off_b)
    # A constant series can leave a rounding error instead of zero.
    if size_a <= 1e-12 * math.hypot(*a) or size_b <= 1e-12 * math.hypot(*b):
        return None
    total = math.fsum(
        x / size_a * (y / size_b) for x, y in zip(off_a, off_b, strict=True)
    )
    return max(-1.0, min(1.0, total))


def _changes(values: Sequence[float], relative: bool) -> list[float]:
    steps = zip(values, values[1:], strict=False)
    return [b / a - 1 if relative else b - a for a, b in steps]


def _pair(
    first: str,
    second: str,
    a: list[float],
    b: list[float],
    unit_a: str,
    unit_b: str,
) -> PairReport:
    notes = []
    relative = min(*a, *b) > 0
    correlation = correlate(a, b)
    of_changes = correlate(_changes(a, relative), _changes(b, relative))
    if len(a) < _MINIMUM:
        notes.append(f"Correlation needs {_MINIMUM} shared observations.")
    elif correlation is None:
        notes.append("Correlation is undefined for a constant series.")
    elif of_changes is None:
        notes.append("The changes are too few or constant, so they do not correlate.")
    ratio = None
    if 0 in b:
        notes.append(f"The ratio is undefined because {second} contains zero.")
    else:
        ratios = [x / y for x, y in zip(a, b, strict=True)]
        ratio = RatioReport(ratios[-1], fmean(ratios), min(ratios), max(ratios))
    spreads = [x - y for x, y in zip(a, b, strict=True)]
    if unit_a != unit_b:
        notes.append(f"Ratio and spread mix units ({unit_a} and {unit_b}).")
    return PairReport(
        first=first,
        second=second,
        correlation=correlation,
        correlation_of_changes=of_changes,
        changes="percent" if relative else "difference",
        ratio=ratio,
        spread=SpreadReport(spreads[-1], fmean(spreads), pstdev(spreads)),
        notes=notes,
    )
