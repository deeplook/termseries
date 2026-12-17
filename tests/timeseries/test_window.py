"""Common time-range contracts for the CLI, TUI and live viewer."""

import math
from datetime import datetime, timedelta, timezone

import pytest

from termseries.sources.yahoo import yahoo_auto_interval
from termseries.timeseries.periods import past_window_bounds
from termseries.timeseries.windows import fetch_window, filtered_data

NOW = datetime(2026, 1, 7, tzinfo=timezone.utc)
DAY = timedelta(days=1)


def test_fetch_window_recomputed_on_reload():
    bounds = (NOW - DAY, None)
    assert fetch_window(bounds, NOW) == f"2d@{int((NOW - DAY).timestamp())}"
    assert fetch_window(bounds, NOW + DAY) == f"3d@{int((NOW - DAY).timestamp())}"
    window = fetch_window((NOW - DAY, NOW), NOW + DAY)
    assert past_window_bounds(window) == (NOW - DAY, NOW)
    open_start = fetch_window((None, NOW), NOW + DAY)
    assert past_window_bounds(open_start) == (
        datetime(1900, 1, 1, tzinfo=timezone.utc),
        NOW,
    )
    assert fetch_window((None, NOW), NOW) == "max"


def test_first_and_explicit_windows_match():
    points = [(NOW - DAY, 1.0), (NOW, 2.0), (NOW + DAY, 3.0)]
    data = {"A": points, "B": points[1:]}
    bounds = (NOW - DAY, NOW)
    result, limits = filtered_data(data, None, "1d", "connect")
    assert result == {"A": points[:2], "B": points[1:2]}
    assert limits == bounds
    assert (result, limits) == filtered_data(data, bounds, None, "connect")
    assert (result, limits) == filtered_data(data, (None, NOW), None, "connect")
    assert len(data["A"]) == 3


def test_gaps_after_filtering():
    points = [(NOW - DAY, 1.0), (NOW, 2.0), (NOW + DAY, 3.0)]
    points.extend([(NOW + DAY + timedelta(minutes=i), 4.0) for i in (1, 2)])
    result, limits = filtered_data({"A": points}, (NOW, None), None, "1h")
    assert limits == (NOW, points[-1][0])
    assert len(result["A"]) == 5
    assert math.isnan(result["A"][1][1])


def test_window_empty_series_names():
    with pytest.raises(RuntimeError, match="for: B"):
        filtered_data(
            {"A": [(NOW, 1.0)], "B": [(NOW - DAY, 2.0)]}, (NOW, None), None, "connect"
        )


@pytest.mark.parametrize(
    ("duration", "expected"),
    [
        (DAY, "5m"),
        (DAY + timedelta(microseconds=1), "15m"),
        (6 * DAY, "15m"),
        (7 * DAY, "15m"),
        (7 * DAY + timedelta(seconds=1), "1d"),
    ],
)
def test_auto_interval_excludes_fetch_padding(duration, expected):
    assert yahoo_auto_interval(fetch_window((NOW - duration, None), NOW)) == expected
