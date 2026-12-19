"""The values behind a chart as CSV and JSON."""

from __future__ import annotations

import csv
import json
import math
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from termseries.chart.export import ChartTable, chart_table, to_csv, to_json
from termseries.types import Mode, TimeSeries

START = datetime(2024, 1, 1, tzinfo=timezone.utc)


def daily(*values: float) -> TimeSeries:
    return [(START + timedelta(days=i), value) for i, value in enumerate(values)]


def values(table: ChartTable, name: str) -> list[float]:
    return [value for _, value in table.series[name]]


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        ("absolute", [2, 4, 3]),
        ("log", [2, 4, 3]),
        ("indexed", [100, 200, 150]),
        ("drawdown", [0, 0, -25]),
        ("returns", [100, -25]),
        ("cumulative", [2, 6, 9]),
        ("delta", [2, -1]),
    ],
)
def test_values_per_mode(mode: str, expected: list[float]) -> None:
    table = chart_table({"A": daily(2, 4, 3)}, mode, timezone.utc)
    assert table.x == "time"
    assert values(table, "A") == pytest.approx(expected)


def test_modes_that_combine_series() -> None:
    data = {"A": daily(2, 4, 3), "B": daily(1, 8, 3)}
    relative = chart_table(data, "relative", timezone.utc)
    assert values(relative, "A/B") == [2, 0.5, 1]
    rank = chart_table(data, "rank", timezone.utc)
    assert (values(rank, "A"), values(rank, "B")) == ([1, 2, 1], [2, 1, 1])


def test_aligned_uses_elapsed_days() -> None:
    events = {"A": START + timedelta(days=1)}
    table = chart_table({"A": daily(2, 4, 3)}, "aligned", timezone.utc, align=events)
    assert table.x == "elapsed_days"
    assert table.series["A"] == [(-1, 50), (0, 100), (1, 75)]
    raw = chart_table({"A": daily(2, 4)}, "aligned", None, aligned_values="raw")
    assert raw.series["A"] == [(0, 2), (1, 4)]


def test_ridge_is_a_density_over_values() -> None:
    table = chart_table({"A": daily(*range(20))}, "ridge", timezone.utc)
    assert table.x == "value"
    ((name, points),) = table.series.items()
    assert name.startswith("A (2024")
    assert max(density for _, density in points) == pytest.approx(1)


def test_every_mode_can_be_written() -> None:
    data = {"A": daily(*range(1, 30)), "B": daily(*range(30, 1, -1))}
    for mode in Mode:
        table = chart_table(data, mode.value, timezone.utc)
        rows = list(csv.reader(to_csv(table).splitlines()))
        assert rows[0] == [table.x, *table.series]
        assert len(rows) > 10
        assert json.loads(to_json(table, mode=mode.value, period="max"))["series"]


def test_csv_joins_series_on_time() -> None:
    table = chart_table({"A": daily(1, 2), "B": daily(5)}, "absolute", timezone.utc)
    assert to_csv(table).splitlines() == [
        "time,A,B",
        "2024-01-01T00:00:00+00:00,1.0,5.0",
        "2024-01-02T00:00:00+00:00,2.0,",
    ]


def test_csv_keeps_repeated_times() -> None:
    points = [(START, 1.0), (START, 2.0)]
    table = chart_table({"A": points, "B": [(START, 3.0)]}, "absolute", timezone.utc)
    rows = [line.split(",")[1:] for line in to_csv(table).splitlines()[1:]]
    assert rows == [["1.0", "3.0"], ["2.0", ""]]


def test_hour_repeated_by_daylight_saving_stays_apart() -> None:
    # 02:30 in Berlin happens twice on this night.
    first = datetime(2024, 10, 27, 0, 30, tzinfo=timezone.utc)
    data = {"A": [(first, 1.0)], "B": [(first + timedelta(hours=1), 2.0)]}
    table = chart_table(data, "absolute", ZoneInfo("Europe/Berlin"))
    assert to_csv(table).splitlines()[1:] == [
        "2024-10-27T02:30:00+02:00,1.0,",
        "2024-10-27T02:30:00+01:00,,2.0",
    ]


def test_undefined_values() -> None:
    table = chart_table({"A": daily(0, 1, 2)}, "returns", timezone.utc)
    assert math.isnan(values(table, "A")[0])
    assert to_csv(table).splitlines()[1].endswith(",")
    report = json.loads(to_json(table, mode="returns", period="max"))
    assert report["series"]["A"][0] == ["2024-01-02T00:00:00+00:00", None]


def test_no_data() -> None:
    with pytest.raises(ValueError, match="No data"):
        chart_table({"A": []}, "absolute", timezone.utc)
