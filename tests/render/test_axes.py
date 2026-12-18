"""Calendar labels without rasterization or image comparisons."""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import matplotlib.dates as mdates
import pytest
from matplotlib.figure import Figure

from termseries.render.axes import format_time_axis


@pytest.mark.parametrize("cycle", ["1w", "quarter", "14d"])
def test_seasonal_ticks(cycle):
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    ax = Figure().subplots()
    format_time_axis(
        ax, (start, start + timedelta(days=7)), timezone.utc, "seasonal", cycle
    )
    if cycle == "1w":
        assert [t.get_text() for t in ax.get_xticklabels()] == [
            "Monday",
            "Tuesday",
            "Wednesday",
            "Thursday",
            "Friday",
            "Saturday",
            "Sunday",
        ]
    else:
        formatter = ax.xaxis.get_major_formatter()
        assert formatter(mdates.date2num(start + timedelta(days=4))) == "Day 5"


def test_short_dst_transition_labels_include_seconds_and_offsets():
    transition = datetime(2026, 10, 25, 1, tzinfo=timezone.utc)
    before = transition - timedelta(seconds=1)
    ax = Figure().subplots()
    format_time_axis(
        ax, (before, transition), ZoneInfo("Europe/Berlin"), "absolute", None
    )
    formatter = ax.xaxis.get_major_formatter()
    assert formatter(mdates.date2num(before)) == "02:59:59\n+0200"
    assert formatter(mdates.date2num(transition)) == "02:00:00\n+0100"


def test_decade_uses_yearly_dividers():
    ax = Figure().subplots()
    bounds = (
        datetime(2010, 1, 1, tzinfo=timezone.utc),
        datetime(2020, 1, 1, tzinfo=timezone.utc),
    )
    format_time_axis(ax, bounds, timezone.utc, "absolute", None)
    assert isinstance(ax.xaxis.get_minor_locator(), mdates.YearLocator)
