"""Backend-independent numerical chart transformations."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, tzinfo
from typing import Any

from termseries.seasonal import SECONDS_PER_WEEK, parse_cycle
from termseries.types import TimeSeries

_Transform = Callable[[Sequence[Any], Sequence[float]], tuple[list[Any], list[float]]]


def _transform_indexed(
    xs: Sequence[Any], ys: Sequence[float]
) -> tuple[list[Any], list[float]]:
    if not ys:
        return list(xs), list(ys)
    base = ys[0]
    if base == 0 or math.isnan(base):
        # No meaningful "% of start" when the baseline is 0 or missing.
        return list(xs), [float("nan")] * len(ys)
    return list(xs), [100.0 * y / base for y in ys]


def _transform_drawdown(
    xs: Sequence[Any], ys: Sequence[float]
) -> tuple[list[Any], list[float]]:
    if not ys:
        return list(xs), list(ys)
    peak: float | None = None
    dd: list[float] = []
    for y in ys:
        if math.isnan(y):
            dd.append(float("nan"))
        else:
            peak = y if peak is None else max(peak, y)
            dd.append(float("nan") if peak == 0 else (y / peak - 1.0) * 100.0)
    return list(xs), dd


def _transform_returns(
    xs: Sequence[Any], ys: Sequence[float]
) -> tuple[list[Any], list[float]]:
    if len(ys) < 2:
        return [], []
    returns: list[float] = []
    for i in range(1, len(ys)):
        prev = ys[i - 1]
        if prev == 0 or math.isnan(prev) or math.isnan(ys[i]):
            returns.append(float("nan"))
        else:
            returns.append((ys[i] / prev - 1.0) * 100.0)
    return list(xs[1:]), returns


def _transform_cumulative(
    xs: Sequence[Any], ys: Sequence[float]
) -> tuple[list[Any], list[float]]:
    if not ys:
        return list(xs), list(ys)
    cumulative: list[float] = []
    total = 0.0
    for y in ys:
        if math.isnan(y):
            cumulative.append(float("nan"))
        else:
            total += y
            cumulative.append(total)
    return list(xs), cumulative


def _transform_delta(
    xs: Sequence[Any], ys: Sequence[float]
) -> tuple[list[Any], list[float]]:
    if len(ys) < 2:
        return [], []
    return list(xs[1:]), [ys[i] - ys[i - 1] for i in range(1, len(ys))]


_TRANSFORMS: dict[str, _Transform] = {
    "indexed": _transform_indexed,
    "drawdown": _transform_drawdown,
    "returns": _transform_returns,
    "cumulative": _transform_cumulative,
    "delta": _transform_delta,
}


def prepare_series(
    series: dict[str, TimeSeries], mode: str, target_tz: tzinfo | None
) -> dict[str, TimeSeries]:
    """Prepare ordinary time-axis charts, preserving undefined samples as gaps."""
    if mode == "relative":
        if len(series) != 2:
            raise ValueError(
                "Relative mode requires exactly 2 series (e.g. AAPL MSFT)."
            )
        a, b = series
        left = {dt.astimezone(target_tz).date(): v for dt, v in series[a]}
        right = {dt.astimezone(target_tz).date(): v for dt, v in series[b]}
        common = sorted(left.keys() & right.keys())
        if not common:
            raise RuntimeError(f"No overlapping dates for {a} and {b}.")
        series = {
            f"{a}/{b}": [
                (
                    datetime.combine(day, datetime.min.time(), target_tz),
                    left[day] / right[day] if right[day] else math.nan,
                )
                for day in common
            ]
        }
    transform = _TRANSFORMS.get(mode)
    prepared: dict[str, TimeSeries] = {}
    for name, points in series.items():
        xs = [dt.astimezone(target_tz) for dt, _ in points]
        ys = [v for _, v in points]
        if transform:
            xs, ys = transform(xs, ys)
        prepared[name] = [
            (dt, v if math.isfinite(v) and (mode != "log" or v > 0) else math.nan)
            for dt, v in zip(xs, ys, strict=True)
        ]
    if mode in ("returns", "delta") and not any(prepared.values()):
        raise ValueError(
            f"{mode.title()} requires at least two observations in a series."
        )
    if not any(math.isfinite(v) for points in prepared.values() for _, v in points):
        reason = {
            "log": "Log mode requires positive values.",
            "indexed": "Indexed mode requires a nonzero, finite baseline.",
            "relative": "Relative mode requires a nonzero denominator.",
        }.get(mode, "")
        raise ValueError(f"No finite values to plot. {reason}".rstrip())
    return prepared


def validate_data(series: dict[str, TimeSeries]) -> None:
    if not any(series.values()):
        raise ValueError("No data series provided.")


@dataclass(frozen=True)
class ChartSpec:
    """Numerical data and axes for charts with a time axis."""

    series: dict[str, TimeSeries]
    xlabel: str
    ylabel: str
    scale: str


def prepare_chart(
    series: dict[str, TimeSeries],
    mode: str,
    target_tz: tzinfo | None,
    tz: str,
    value_unit: str,
    interval_label: str,
    cycle: str | None,
    cycle_count: int | None,
) -> ChartSpec:
    data = prepare_series(series, mode, target_tz)
    names = list(series)
    is_stock = value_unit == "USD"
    tz_label = tz
    if mode == "seasonal":
        xlabel_spec = parse_cycle(cycle) if cycle else None
        # Only mention the timezone when it can actually change what's
        # displayed: day-or-finer calendar-aligned boundaries (quarter,
        # week) are tz-sensitive, but the year axis only shows month
        # names (a tz shift near midnight is invisible at that
        # resolution) and duration/chunk cycles are anchored to elapsed
        # time from the first point, so tz has no effect on them at all.
        show_tz = False
        if xlabel_spec is None:
            position, cycle_unit = "Day of cycle", "cycles"
            show_tz = True
        elif xlabel_spec.kind == "year":
            position, cycle_unit = "Month of year", "years"
        elif xlabel_spec.kind == "quarter":
            position, cycle_unit = "Day of quarter", "quarters"
            show_tz = True
        elif xlabel_spec.duration_seconds == SECONDS_PER_WEEK:
            position, cycle_unit = "Day of week", "weeks"
            show_tz = True
        else:
            position, cycle_unit = "Day of chunk", "chunks"
        count_str = f"{cycle_count} " if cycle_count is not None else ""
        tz_part = f"{tz_label}, " if show_tz else ""
        xlabel = f"{position} ({tz_part}{count_str}{cycle_unit} overlaid)"
    else:
        xlabel = f"Date ({tz_label})"
    ylabel = {
        "absolute": f"Close ({value_unit})" if is_stock else value_unit,
        "indexed": "% of start",
        "log": f"Close ({value_unit}, log)" if is_stock else f"{value_unit} (log)",
        "drawdown": "% from peak",
        "returns": f"{interval_label} change (%)",
        "relative": f"{names[0]}/{names[1]} ratio" if mode == "relative" else "",
        "cumulative": f"Cumulative ({value_unit})",
        "delta": f"{interval_label} change ({value_unit})",
        "seasonal": f"Close ({value_unit})" if is_stock else value_unit,
    }

    return ChartSpec(
        data, xlabel, ylabel.get(mode, value_unit), "log" if mode == "log" else "linear"
    )
