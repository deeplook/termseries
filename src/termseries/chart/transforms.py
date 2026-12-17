"""Numerical transformations of a series: indexed, returns, drawdown and more."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from datetime import date, datetime, tzinfo
from typing import Any

from termseries.types import TimeSeries

_Transform = Callable[[Sequence[Any], Sequence[float]], tuple[list[Any], list[float]]]


def baseline_date(baseline: str) -> date | None:
    """Parse an indexed reference day without accepting partial dates or times."""
    if baseline in ("start", "end"):
        return None
    try:
        day = date.fromisoformat(baseline)
        if day.isoformat() == baseline:
            return day
    except ValueError:
        pass
    raise ValueError("--baseline expects start, end or YYYY-MM-DD.")


def _baseline_index(
    name: str, xs: list[datetime], ys: list[float], baseline: str, day: date | None
) -> int:
    if baseline == "start":
        # Preserve the original blank-series behavior for an invalid start.
        return 0
    index = len(ys) - 1
    if day is not None:
        index = next(
            (i for i, dt in enumerate(xs) if dt.date() >= day and math.isfinite(ys[i])),
            -1,
        )
    if index < 0 or not math.isfinite(ys[index]) or ys[index] == 0:
        raise ValueError(f"{name}: no nonzero, finite baseline for {baseline}.")
    return index


def _transform_indexed(
    xs: Sequence[Any], ys: Sequence[float], *, index: int = 0
) -> tuple[list[Any], list[float]]:
    if not ys:
        return list(xs), list(ys)
    base = ys[index]
    if base == 0 or not math.isfinite(base):
        return list(xs), [float("nan")] * len(ys)
    return list(xs), [y / base * 100.0 for y in ys]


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
    "drawdown": _transform_drawdown,
    "returns": _transform_returns,
    "cumulative": _transform_cumulative,
    "delta": _transform_delta,
}


def prepare_series(
    series: dict[str, TimeSeries],
    mode: str,
    target_tz: tzinfo | None,
    *,
    baseline: str = "start",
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
    day = baseline_date(baseline)
    transform = _TRANSFORMS.get(mode)
    prepared: dict[str, TimeSeries] = {}
    for name, points in series.items():
        xs = [dt.astimezone(target_tz) for dt, _ in points]
        ys = [v for _, v in points]
        if mode == "indexed":
            index = _baseline_index(name, xs, ys, baseline, day)
            xs, ys = _transform_indexed(xs, ys, index=index)
        elif transform:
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
