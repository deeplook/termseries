"""Draw specialized Matplotlib coordinate systems on an existing axis."""

from __future__ import annotations

from datetime import datetime, tzinfo

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.axes import Axes

from termseries.types import TimeSeries


def draw_rank(
    ax: Axes,
    series: dict[str, TimeSeries],
    display_names: dict[str, str],
    line_style: str,
    rank_ties: str,
    rank_one: str,
    tz: str,
    target_tz: tzinfo | None,
    xlim: tuple[datetime, datetime] | None,
) -> None:
    from termseries.chart.modes.rank import prepare_rank

    ranked, segments, limits = prepare_rank(series, line_style, rank_ties, rank_one)
    for index, (name, (rank_times, ranks, _)) in enumerate(ranked.items()):
        rank_marker = ("o", "s", "^", "D", "v", "P", "X")[index % 7]
        (line,) = ax.plot(
            rank_times,  # type: ignore[arg-type]
            ranks,
            label=display_names[name],
            linestyle="none",
            marker=rank_marker,
            markersize=8 + 2 * (len(series) - index),
            markerfacecolor="none",
            markeredgewidth=1.2,
        )
        for start, low, end, high in segments[name]:
            ax.plot(
                [start, end],  # type: ignore[arg-type]
                [low, high],
                color=line.get_color(),
                linewidth=2,
            )
    ax.set_yticks(range(1, len(series) + 1))
    ax.set_ylim(*limits)
    ax.set_axisbelow(True)
    ax.grid(False, axis="both", which="both")
    ax.grid(True, axis="y", which="major", color="gray", alpha=0.22, linewidth=0.7)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(axis="both", which="both", length=0)
    ax.tick_params(axis="x", labelbottom=True)
    ax.tick_params(axis="y", labelleft=True)
    ax.set_ylabel("Rank (1 = highest)")
    ax.set_xlabel(f"Time ({tz})")
    locator = mdates.AutoDateLocator(tz=target_tz)  # type: ignore[no-untyped-call]
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(
        mdates.ConciseDateFormatter(locator, tz=target_tz)  # type: ignore[no-untyped-call]
    )
    if xlim is not None:
        ax.set_xlim(*xlim)  # type: ignore[arg-type]


def draw_aligned(
    ax: Axes,
    series: dict[str, TimeSeries],
    display_names: dict[str, str],
    align: dict[str, datetime] | None,
    aligned_values: str,
    value_unit: str,
    drawstyle: str,
) -> None:
    from termseries.chart.modes.aligned import prepare_aligned

    aligned, unit_label, aligned_unit = prepare_aligned(
        series, align, aligned_values, value_unit
    )
    for name, (elapsed, observations) in aligned.items():
        ax.plot(
            elapsed,
            observations,
            label=display_names[name],
            drawstyle=drawstyle,
        )
    ax.axvline(0, color="gray", linestyle=":", linewidth=1)
    ax.set_xlabel(f"{unit_label} since event")
    ax.set_ylabel(aligned_unit)


def draw_ridge(
    ax: Axes,
    series: dict[str, TimeSeries],
    cycle: str | None,
    ridge_values: str,
    ridge_layout: str,
    target_tz: tzinfo | None,
    value_unit: str,
) -> None:
    from termseries.chart.modes.ridge import prepare_ridge

    curves, rows, ridge_unit = prepare_ridge(
        series, cycle, ridge_values, ridge_layout, target_tz, value_unit
    )
    palette_colors = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    ridge_colors = {
        name: palette_colors[i % len(palette_colors)] for i, name in enumerate(series)
    }
    for label, row, ridge_x, ridge_y, _ in curves:
        (line,) = ax.plot(
            ridge_x,
            ridge_y,
            label=label,
            color=ridge_colors[label.rsplit(" (", 1)[0]],
        )
        ax.fill_between(ridge_x, row, ridge_y, color=line.get_color(), alpha=0.4)
    ax.set_yticks(range(len(rows)), rows)
    ax.set_xlabel(ridge_unit)
    ax.set_ylabel("Period (peak-normalized density)")
