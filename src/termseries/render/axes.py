"""Calendar dividers and tick formatting for time-based plots."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone, tzinfo
from typing import Any

import matplotlib.dates as mdates
from matplotlib.axes import Axes
from matplotlib.ticker import FuncFormatter

from termseries.chart.modes.seasonal import SECONDS_PER_WEEK, WEEKDAY_NAMES, parse_cycle


def _calendar_divider_locator(
    start: datetime, end: datetime, tz: tzinfo | None
) -> mdates.DateLocator:
    """Choose unobtrusive calendar dividers for the visible time span.

    Locators receive the display timezone so a daily divider occurs at local
    midnight, rather than necessarily at midnight UTC.
    """
    span = end - start
    if span <= timedelta(days=2):
        return mdates.HourLocator(interval=6, tz=tz)  # type: ignore[no-untyped-call]
    if span <= timedelta(days=45):
        return mdates.DayLocator(interval=1, tz=tz)  # type: ignore[no-untyped-call]
    if span <= timedelta(days=548):
        return mdates.MonthLocator(interval=1, tz=tz)  # type: ignore[no-untyped-call]
    if span <= timedelta(days=2190):
        return mdates.MonthLocator(interval=3, tz=tz)  # type: ignore[no-untyped-call]
    return mdates.YearLocator(tz=tz)  # type: ignore[no-untyped-call]


def _xtick_labels_fit_horizontally(fig: Any, ax: Any) -> bool:
    """Whether the current x tick labels can sit horizontally without overlap.

    Draws the canvas once (at the default rotation/alignment) to measure
    each label's actual rendered width, then checks neighboring labels for
    overlap. Short label sets (e.g. weekday names) usually fit fine
    unrotated; long or numerous labels (e.g. "2024-05-01") usually don't --
    this replaces a fixed always-rotate rule with a per-chart check.
    """
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    labels = [label for label in ax.get_xticklabels() if label.get_text()]
    if len(labels) < 2:
        return True
    boxes = sorted(
        (label.get_window_extent(renderer=renderer) for label in labels),
        key=lambda box: box.x0,
    )
    padding_px = 4  # breathing room between adjacent labels
    return all(
        boxes[i].x1 + padding_px <= boxes[i + 1].x0 for i in range(len(boxes) - 1)
    )


def format_time_axis(
    ax: Axes,
    xlim: tuple[datetime, datetime] | None,
    target_tz: tzinfo | None,
    mode: str,
    cycle: str | None,
) -> None:
    if xlim is not None:
        left, right = xlim
        # datetime bounds are runtime-valid but untyped in matplotlib's
        # set_xlim stub.
        ax.set_xlim(left.astimezone(target_tz), right.astimezone(target_tz))  # type: ignore[arg-type]

    left_num, right_num = ax.get_xlim()
    visible_start = mdates.num2date(  # type: ignore[no-untyped-call]
        left_num, tz=target_tz
    )
    visible_end = mdates.num2date(  # type: ignore[no-untyped-call]
        right_num, tz=target_tz
    )
    ax.xaxis.set_minor_locator(
        _calendar_divider_locator(visible_start, visible_end, target_tz)
    )
    if mode == "seasonal":
        cycle_spec = parse_cycle(cycle) if cycle else None
        if cycle_spec is not None and cycle_spec.kind == "year":
            # Points are projected onto a shared synthetic reference year
            # so cycles overlay; showing that fake year on tick labels
            # (the default formatter's "%Y-%m" etc.) would be
            # misleading, so drop it. Month boundaries are already
            # marked by the minor gridlines (set above); tick on the
            # 15th of every month instead so the "Jan"/"Feb"/... label
            # sits centered under that month's points rather than at
            # their left edge, and every month gets its own label
            # regardless of how many ticks the default locator would
            # otherwise have picked for this span.
            ax.xaxis.set_major_locator(
                mdates.DayLocator(bymonthday=15, tz=target_tz)  # type: ignore[no-untyped-call]
            )
            ax.xaxis.set_major_formatter(
                mdates.DateFormatter("%b", tz=target_tz)  # type: ignore[no-untyped-call]
            )
            ax.tick_params(axis="x", which="major", length=0)
        elif cycle_spec is not None and cycle_spec.duration_seconds == SECONDS_PER_WEEK:
            # Weeks are calendar-aligned to Monday (see wrap_series), so
            # the day-within-cycle offset lines up with the real weekday.
            def _weekday_of_cycle(x: float, _pos: object = None) -> str:
                dt = mdates.num2date(x, tz=target_tz)  # type: ignore[no-untyped-call]
                day_index: int = (dt.timetuple().tm_yday - 1) % 7
                return WEEKDAY_NAMES[day_index]

            # A 5-7 day span is narrow enough that the default
            # AutoDateLocator picks sub-day tick spacing, which would
            # duplicate the same weekday label on two ticks -- pin one
            # tick per calendar day instead, centered at noon so the
            # label sits under the middle of that day's points rather
            # than at their left edge (midnight).
            ax.xaxis.set_major_locator(
                mdates.HourLocator(byhour=[12], tz=target_tz)  # type: ignore[no-untyped-call]
            )
            ax.xaxis.set_major_formatter(FuncFormatter(_weekday_of_cycle))
            # The day boundaries are already marked by the minor
            # gridlines (set above); a tick mark at noon too would be a
            # redundant second marker floating mid-day, so keep the
            # label but drop its tick line.
            ax.tick_params(axis="x", which="major", length=0)
        else:
            # For "quarter"/duration cycles every chunk is remapped onto
            # the *same* reference window regardless of which real
            # month it came from (e.g. Q2's April lands where Q1's
            # January does), so a month/day label would misreport the
            # real calendar date. Label by day-within-cycle instead.
            def _day_of_cycle(x: float, _pos: object = None) -> str:
                dt = mdates.num2date(x, tz=target_tz)  # type: ignore[no-untyped-call]
                return f"Day {dt.timetuple().tm_yday}"

            ax.xaxis.set_major_formatter(FuncFormatter(_day_of_cycle))
    elif right_num - left_num <= 2 and (
        visible_start.astimezone(target_tz).utcoffset()
        != visible_end.astimezone(target_tz).utcoffset()
    ):
        # Locate in UTC so a repeated local hour gets two distinct ticks.
        # Convert only the labels, including the offset on each side.
        ax.xaxis.set_major_locator(mdates.AutoDateLocator(tz=timezone.utc))  # type: ignore[no-untyped-call]

        def _transition_label(x: float, _pos: object = None) -> str:
            instant: datetime = mdates.num2date(x, tz=timezone.utc)  # type: ignore[no-untyped-call]
            fmt = "%m-%d %H:%M" if right_num - left_num >= 1 else "%H:%M"
            if (right_num - left_num) * 86400 < 600:
                fmt = "%H:%M:%S"
            return instant.astimezone(target_tz).strftime(fmt + "\n%z")

        ax.xaxis.set_major_formatter(FuncFormatter(_transition_label))
    ax.set_axisbelow(True)
    ax.grid(
        True,
        which="minor",
        axis="x",
        color="0.5",
        alpha=0.22,
        linewidth=0.7,
    )
