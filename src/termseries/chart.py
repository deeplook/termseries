"""Backend-independent numerical chart transformations."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, tzinfo
from typing import Any

from termseries.seasonal import SECONDS_PER_WEEK, parse_cycle
from termseries.types import Mode, TimeSeries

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


def mode_choices(baseline: str) -> dict[str, str]:
    """Selectable mode identifiers and labels shared by both interactive UIs."""
    choices = {}
    for mode in Mode:
        if mode == Mode.indexed:
            choices["indexed"] = "Indexed (start)"
            choices["indexed-end"] = "Indexed (end)"
            if baseline_date(baseline):
                choices[f"indexed-{baseline}"] = f"Indexed ({baseline})"
        else:
            choices[mode.value] = mode.value.title()
    return choices


def mode_choice(mode: str, baseline: str) -> str:
    if mode == "indexed" and baseline != "start":
        return f"indexed-{baseline}"
    return mode


def split_mode_choice(choice: str) -> tuple[str, str]:
    if choice.startswith("indexed-"):
        baseline = choice.removeprefix("indexed-")
        baseline_date(baseline)
        return "indexed", baseline
    return choice, "start"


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


def validate_data(series: dict[str, TimeSeries]) -> None:
    if not any(series.values()):
        raise ValueError("No data series provided.")


#: Modes whose values keep the unit of the data, so a second y-axis with its
#: own unit is meaningful. The other modes plot unit-free percentages or ranks,
#: combine series, or use a synthetic x-axis.
RIGHT_AXIS_MODES = ("absolute", "log", "cumulative", "delta")


def split_right_axis(
    names: Sequence[str], right: Sequence[str], mode: str
) -> tuple[str, ...]:
    """Check a right-axis selection against the series names and the mode.

    Returns the selected names in series order. Raises ``ValueError`` when the
    mode has no unit to show on a second axis, a name is unknown, or no series
    would remain on the left axis.
    """
    if not right:
        return ()
    if mode not in RIGHT_AXIS_MODES:
        raise ValueError(
            f"A right y-axis requires mode {', '.join(RIGHT_AXIS_MODES[:-1])} "
            f"or {RIGHT_AXIS_MODES[-1]}, not {mode}."
        )
    unknown = [name for name in right if name not in names]
    if unknown:
        raise ValueError(
            f"Right-axis series not found: {', '.join(unknown)} "
            f"(available: {', '.join(names)})."
        )
    selected = tuple(name for name in names if name in right)
    if len(selected) == len(names):
        raise ValueError("At least one series must stay on the left y-axis.")
    return selected


def _ylabel(mode: str, value_unit: str, names: Sequence[str], interval: str) -> str:
    """The y-axis label of *mode* for values measured in *value_unit*."""
    is_stock = value_unit == "USD"
    labels = {
        "absolute": f"Close ({value_unit})" if is_stock else value_unit,
        "log": f"Close ({value_unit}, log)" if is_stock else f"{value_unit} (log)",
        "drawdown": "% from peak",
        "returns": f"{interval} change (%)",
        "relative": f"{names[0]}/{names[1]} ratio" if mode == "relative" else "",
        "cumulative": f"Cumulative ({value_unit})",
        "delta": f"{interval} change ({value_unit})",
        "seasonal": f"Close ({value_unit})" if is_stock else value_unit,
    }
    return labels.get(mode, value_unit)


@dataclass(frozen=True)
class ChartSpec:
    """Numerical data and axes for charts with a time axis.

    ``right`` names the series drawn against a second y-axis on the right,
    labelled ``right_ylabel``; the other series use the left axis and
    ``ylabel``. Both axes share ``scale``.
    """

    series: dict[str, TimeSeries]
    xlabel: str
    ylabel: str
    scale: str
    right: tuple[str, ...] = ()
    right_ylabel: str | None = None


def prepare_chart(
    series: dict[str, TimeSeries],
    mode: str,
    target_tz: tzinfo | None,
    tz: str,
    value_unit: str,
    interval_label: str,
    cycle: str | None,
    cycle_count: int | None,
    *,
    baseline: str = "start",
    right: Sequence[str] = (),
    right_unit: str | None = None,
) -> ChartSpec:
    """Transform *series* for *mode* and derive the axis labels.

    *right* names series for a second y-axis on the right, whose values are
    measured in *right_unit* (default: *value_unit*). Units only label the
    axes; values are never converted.
    """
    names = list(series)
    right_names = split_right_axis(names, right, mode)
    if right_unit is not None and not right_names:
        raise ValueError("A right-axis unit requires right-axis series.")
    data = prepare_series(series, mode, target_tz, baseline=baseline)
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
    ylabel = (
        f"% of {baseline}"
        if mode == "indexed"
        else _ylabel(mode, value_unit, names, interval_label)
    )
    right_ylabel = (
        _ylabel(mode, right_unit or value_unit, names, interval_label)
        if right_names
        else None
    )
    return ChartSpec(
        data,
        xlabel,
        ylabel,
        "log" if mode == "log" else "linear",
        right=right_names,
        right_ylabel=right_ylabel,
    )
