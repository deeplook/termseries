"""Gap detection and NaN insertion for time series data."""

from __future__ import annotations

from datetime import timedelta
from statistics import median

from termseries.timeseries.periods import parse_period
from termseries.timeseries.trading import TradingClock
from termseries.types import TimeSeries


def insert_gaps(
    series: TimeSeries,
    threshold: float = 1.5,
    max_gap: timedelta | None = None,
    clock: TradingClock | None = None,
) -> TimeSeries:
    """Detect temporal gaps and insert NaN sentinels to break plot lines.

    Parameters
    ----------
    series : TimeSeries
        Sorted list of ``(datetime, float)`` pairs.
    threshold : float
        Multiplier applied to the median interval.  Intervals exceeding
        ``threshold * median_interval`` are classified as gaps.
    max_gap : timedelta | None
        If given, only gaps **exceeding** this duration receive a NaN
        sentinel.  Gaps at or below *max_gap* are left connected.
    clock : TradingClock | None
        If given, measure every interval in trading time, so that closed-market
        spans neither count as gaps nor lengthen them.

    Returns
    -------
    TimeSeries
        A new list with ``(midpoint, NaN)`` sentinels inserted at each gap.
    """
    if len(series) < 3:
        return list(series)

    positions = [
        clock.position(stamp) if clock else stamp.timestamp() for stamp, _ in series
    ]
    intervals = [b - a for a, b in zip(positions, positions[1:], strict=False)]
    # Zero-length intervals (duplicate/repeated timestamps) aren't a
    # meaningful sampling cadence; exclude them so they don't collapse the
    # median and mask a genuine gap elsewhere in the same series.
    positive_intervals = [i for i in intervals if i > 0]
    if not positive_intervals:
        return list(series)
    med = median(positive_intervals)

    gap_threshold_secs = threshold * med

    result: TimeSeries = [series[0]]
    for i in range(1, len(series)):
        dt_prev, _ = series[i - 1]
        dt_cur, _ = series[i]
        interval_secs = intervals[i - 1]

        if interval_secs > gap_threshold_secs and (
            max_gap is None or interval_secs > max_gap.total_seconds()
        ):
            if clock:
                midpoint = clock.at((positions[i - 1] + positions[i]) / 2)
            else:
                midpoint = dt_prev + (dt_cur - dt_prev) / 2
            result.append((midpoint, float("nan")))

        result.append(series[i])

    return result


def apply_gaps(
    data: dict[str, TimeSeries], gaps: str, clock: TradingClock | None = None
) -> dict[str, TimeSeries]:
    """Apply gap processing to all series based on a ``--gaps`` value."""
    if gaps == "connect":
        return data
    max_gap = None if gaps == "show" else parse_period(gaps)
    return {
        name: insert_gaps(series, max_gap=max_gap, clock=clock)
        for name, series in data.items()
    }
