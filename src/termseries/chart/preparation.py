"""Prepare series and axis labels for a chart in the chosen mode."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import tzinfo

from termseries.chart.labels import x_axis_label, y_axis_label
from termseries.chart.transforms import prepare_series
from termseries.types import TimeSeries


def validate_data(series: dict[str, TimeSeries]) -> None:
    if not any(series.values()):
        raise ValueError("No data series provided.")


#: Modes whose values keep the unit of the data, so a second y-axis with its
#: own unit is meaningful. The other modes plot unit-free percentages or ranks,
#: combine series, or use a synthetic x-axis.
RIGHT_AXIS_MODES = ("absolute", "log", "cumulative", "delta")


def axes_by_unit(
    names: Sequence[str], units: Mapping[str, str]
) -> tuple[str, str, tuple[str, ...]] | None:
    """Split series over two y-axes when they come in exactly two units.

    *units* maps series names to their units; series without one are left out
    and stay on the left. Returns ``(left unit, right unit, right names)``, the
    left axis taking the unit of the first series that has one. ``None`` means
    there is nothing to split: no unit, one unit, or more than two.
    """
    known = [units[name] for name in names if name in units]
    distinct = list(dict.fromkeys(known))
    if len(distinct) != 2:
        return None
    left, right = distinct
    return left, right, tuple(name for name in names if units.get(name) == right)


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
    xlabel = x_axis_label(mode, tz, cycle, cycle_count)
    ylabel = y_axis_label(mode, value_unit, names, interval_label, baseline=baseline)
    right_ylabel = (
        y_axis_label(mode, right_unit or value_unit, names, interval_label)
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
