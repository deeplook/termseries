"""Shared source fetch windows and exact chart bounds."""

from datetime import datetime

from termseries.timeseries.gaps import apply_gaps
from termseries.timeseries.periods import open_window, parse_period, past_window
from termseries.types import TimeSeries

TimeRange = tuple[datetime | None, datetime | None]


def filtered_data(
    fetched: dict[str, TimeSeries],
    time_range: TimeRange | None,
    first_period: str | None,
    gaps: str,
) -> tuple[dict[str, TimeSeries], tuple[datetime, datetime] | None]:
    """Apply inclusive bounds before inserting gaps. Return concrete display limits."""
    if not any(fetched.values()):
        raise RuntimeError("No observations returned for these source inputs.")
    bounds: TimeRange | None
    if first_period is not None:
        duration = parse_period(first_period)
        assert duration is not None
        start = min(dt for points in fetched.values() for dt, _ in points)
        bounds = (start, start + duration)
    else:
        bounds = time_range
    if bounds is not None:
        start_bound, end_bound = bounds
        fetched = {
            name: [
                (dt, v)
                for dt, v in points
                if (start_bound is None or dt >= start_bound)
                and (end_bound is None or dt <= end_bound)
            ]
            for name, points in fetched.items()
        }
        empty = [name for name, points in fetched.items() if not points]
        if empty:
            raise RuntimeError(
                "No data left after applying the requested time range "
                f"for: {', '.join(empty)}."
            )
        start = start_bound or min(
            dt for points in fetched.values() for dt, _ in points
        )
        end = end_bound or max(dt for points in fetched.values() for dt, _ in points)
        return apply_gaps(fetched, gaps), (start, end)
    return apply_gaps(fetched, gaps), None


def fetch_window(bounds: TimeRange, now: datetime) -> str:
    """Use a rolling window for recent dates to avoid coarse max-history bars."""
    start, end = bounds
    if start is not None and (end is None or end >= now):
        return open_window(start, now)
    if end is not None and end < now:
        return past_window(start, end)
    return "max"
