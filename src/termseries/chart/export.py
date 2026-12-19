"""The numbers behind a chart, as a table in CSV or JSON."""

from __future__ import annotations

import csv
import json
import math
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone, tzinfo
from io import StringIO

from termseries.chart.modes.aligned import align_series
from termseries.chart.modes.rank import rank_series
from termseries.chart.modes.ridge import densities
from termseries.chart.transforms import prepare_series
from termseries.types import TimeSeries

Points = list[tuple[datetime | float, float]]


@dataclass(frozen=True)
class ChartTable:
    """Points per series. *x* says what the first number of a point is.

    It is ``time`` for most modes, ``elapsed_days`` for aligned and ``value``
    for ridge, whose second number is a density.
    """

    x: str
    series: dict[str, Points]


def chart_table(
    data: dict[str, TimeSeries],
    mode: str,
    tz: tzinfo | None,
    *,
    baseline: str = "start",
    cycle: str | None = None,
    align: Mapping[str, datetime] | None = None,
    aligned_values: str = "indexed",
    ridge_values: str = "raw",
) -> ChartTable:
    """Compute the values that *mode* draws.

    Seasonal data must be wrapped into cycles already, as for the renderers.
    Raises ``ValueError`` or ``RuntimeError`` where the chart would fail too.
    """
    if not any(data.values()):
        raise ValueError("No data series provided.")
    result: dict[str, Points] = {}
    if mode == "aligned":
        for name, (days, ys) in align_series(
            data, dict(align or {}), aligned_values
        ).items():
            result[name] = list(zip(days, ys, strict=True))
        return ChartTable("elapsed_days", result)
    if mode == "ridge":
        curves, _ = densities(data, cycle or "year", ridge_values, "stacked", tz)
        for label, _, xs, density in curves:
            result[label] = list(zip(xs, density, strict=True))
        return ChartTable("value", result)
    if mode == "rank":
        for name, (times, _, ranks) in rank_series(data).items():
            result[name] = [
                (stamp.astimezone(tz), rank)
                for stamp, rank in zip(times, ranks, strict=True)
            ]
        return ChartTable("time", result)
    for name, points in prepare_series(data, mode, tz, baseline=baseline).items():
        result[name] = [(stamp, value) for stamp, value in points]
    return ChartTable("time", result)


def _label(x: datetime | float) -> str | float:
    return x.isoformat() if isinstance(x, datetime) else float(x)


def to_csv(table: ChartTable) -> str:
    """One row per x and one column per series. Missing values stay empty."""
    rows: dict[tuple[datetime | float, int], tuple[str | float, dict[str, float]]] = {}
    for name, points in table.series.items():
        # A series can repeat a time. Further rows keep all of its values.
        seen: Counter[datetime | float] = Counter()
        for x, value in points:
            # Compare instants: local times repeat when daylight saving ends.
            at = x.astimezone(timezone.utc) if isinstance(x, datetime) else x
            row = rows.setdefault((at, seen[at]), (_label(x), {}))
            seen[at] += 1
            if math.isfinite(value):
                row[1][name] = float(value)
    text = StringIO()
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow([table.x, *table.series])
    for key in sorted(rows):
        label, values = rows[key]
        writer.writerow([label, *(values.get(name, "") for name in table.series)])
    return text.getvalue()


def to_json(table: ChartTable, *, mode: str, period: str) -> str:
    """Pairs of x and value per series. Undefined values are null."""
    report = {
        "schema_version": 1,
        "mode": mode,
        "period": period,
        "x": table.x,
        "series": {
            name: [
                [_label(x), float(value) if math.isfinite(value) else None]
                for x, value in points
            ]
            for name, points in table.series.items()
        },
    }
    return json.dumps(report, ensure_ascii=False, allow_nan=False) + "\n"
