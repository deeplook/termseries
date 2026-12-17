"""Shared axis labels and shorter series names for legends."""

from __future__ import annotations

from collections.abc import Sequence
from os.path import commonprefix

from termseries.chart.modes.seasonal import SECONDS_PER_WEEK, parse_cycle

_SEPARATORS = ".:/_- "


def strip_common_prefix(names: Sequence[str]) -> tuple[dict[str, str], str]:
    """Drop the prefix shared by all *names*, cutting only after a separator.

    Returns the shortened label of every name and the prefix that was removed
    (empty if nothing was). A prefix is kept when removing it would leave an
    empty label or make two labels equal.
    """
    unchanged = {name: name for name in names}
    if len(set(names)) < 2:
        return unchanged, ""
    prefix = commonprefix(list(names))
    # Cut after the last separator of the prefix; if that leaves bare numbers or
    # clashing labels, try an earlier one.
    for cut in sorted(
        {i + 1 for i, char in enumerate(prefix) if char in _SEPARATORS}, reverse=True
    ):
        labels = {name: name[cut:] for name in names}
        values = list(labels.values())
        if (
            all(value.strip() for value in values)
            and len(set(values)) == len(values)
            and not all(value.isdigit() for value in values)
        ):
            return labels, prefix[:cut]
    return unchanged, ""


def x_axis_label(mode: str, tz: str, cycle: str | None, cycle_count: int | None) -> str:
    """Describe the calendar or seasonal axis in the display timezone."""
    if mode != "seasonal":
        return f"Date ({tz})"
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
    tz_part = f"{tz}, " if show_tz else ""
    return f"{position} ({tz_part}{count_str}{cycle_unit} overlaid)"


def y_axis_label(
    mode: str,
    value_unit: str,
    names: Sequence[str],
    interval: str,
    *,
    baseline: str = "start",
) -> str:
    """The y-axis label of *mode* for values measured in *value_unit*."""
    is_stock = value_unit == "USD"
    labels = {
        "indexed": f"% of {baseline}",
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
