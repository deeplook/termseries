"""Create and close Matplotlib figures and serialize them to PNG."""

from __future__ import annotations

import math
import sys
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any

import matplotlib
import matplotlib.pyplot as plt
from cycler import cycler
from matplotlib.figure import Figure

from termseries.chart.labels import strip_common_prefix
from termseries.chart.legends import corner
from termseries.chart.preparation import prepare_chart, validate_data
from termseries.render.axes import _xtick_labels_fit_horizontally, format_time_axis
from termseries.render.legend import (
    _display_series_name,
    _legend_layout,
    place_axis_legends,
    place_legend,
)
from termseries.render.modes import draw_aligned, draw_rank, draw_ridge
from termseries.terminal.environment import _detect_dark_terminal
from termseries.terminal.geometry import _terminal_pixel_width
from termseries.timeseries.periods import resolve_tz
from termseries.types import TimeSeries


def figure_inches(width: int, height: int, dpi: int = 100) -> tuple[float, float]:
    """Avoid losing a pixel when Matplotlib truncates a float such as 919.999…."""

    def inches(pixels: int) -> float:
        value = pixels / dpi
        return math.nextafter(value, math.inf) if value * dpi < pixels else value

    return inches(width), inches(height)


def _render_png(
    series: dict[str, TimeSeries],
    ratio: tuple[int, int],
    period_label: str,
    figsize: tuple[float, float] | None = None,
    color_cycle: str | None = None,
    mode: str = "absolute",
    value_unit: str = "USD",
    style_override: Path | None = None,
    tz: str = "UTC",
    interval_label: str = "Daily",
    line_style: str = "linear",
    xlim: tuple[datetime, datetime] | None = None,
    theme: str = "auto",
    save_dpi: float | None = None,
    cycle: str | None = None,
    cycle_count: int | None = None,
    align: dict[str, datetime] | None = None,
    aligned_values: str = "indexed",
    rank_ties: str = "dashed",
    rank_one: str = "top",
    ridge_values: str = "raw",
    ridge_layout: str = "stacked",
    title: str | None = None,
    show_legend: bool = True,
    right: tuple[str, ...] = (),
    right_unit: str | None = None,
    time_axis: str = "calendar",
    trading_clock: Any | None = None,
    legends_below: bool | None = None,
    baseline: str = "start",
    legend_loc: str = "auto",
    right_legend_loc: str = "auto",
) -> bytes:
    """Render a time-series chart and return PNG bytes.

    This function is data-source agnostic -- it accepts pre-fetched data and
    does not perform any network I/O.

    Parameters
    ----------
    series : dict[str, TimeSeries]
        Mapping from series name (e.g. "TSLA", "Living Room") to data points.
    ratio : tuple[int, int]
        Aspect ratio (width, height) for the figure.
    period_label : str
        Human-readable period shown in the title (e.g. "7d", "last 24h").
    figsize : tuple[float, float] | None
        Explicit figure size in inches; overrides *ratio* when set.
    color_cycle : str | None
        Matplotlib colormap name for the line color cycle.
    baseline : str
        Indexed reference: start, end or YYYY-MM-DD in the display timezone.
    mode : str
        Chart mode (absolute, indexed, log, drawdown, returns, relative,
        cumulative, delta).
    value_unit : str
        Unit label for the y-axis (e.g. "USD", "C"). Defaults to "USD".
    style_override : Path | None
        Extra .mplstyle file layered on top of the base theme.
    legends_below : bool | None
        With *right*: put the two legends below the plot (``True``) or inside it
        where they cover the least data. ``None`` tries inside first and falls
        back to below.
    right : tuple[str, ...]
        Series drawn against a second y-axis on the right (absolute, log,
        cumulative and delta modes). The others use the left axis.
    right_unit : str | None
        Unit label for the right y-axis; defaults to *value_unit*.
    legend_loc, right_legend_loc : str
        Where the legend of the left and the right y-axis goes: ``auto`` (the
        spot that covers the least data), ``below`` the plot, or a position
        listed in :data:`termseries.chart.legends.LOCATIONS`. Not used by the
        rank, aligned and ridge modes.
    """
    if show_legend and "below" in (legend_loc, right_legend_loc):
        legends_below = True
    options = dict(locals())  # to draw again if the legends need more room
    # Resolve target timezone for x-axis display
    target_tz = resolve_tz(tz)
    if time_axis not in ("calendar", "trading"):
        raise ValueError("Time axis must be calendar or trading.")
    if time_axis == "trading" and (
        trading_clock is None
        or mode in ("relative", "seasonal", "ridge", "rank", "aligned")
    ):
        raise ValueError("Verified sessions and a supported mode are required.")

    names = list(series.keys())
    validate_data(series)
    display_names = {_name: _display_series_name(_name) for _name in names}
    # Legends and lines drop the prefix all series share; titles keep full names.
    legend_names, shared_prefix = strip_common_prefix(list(display_names.values()))
    legend_names = {name: legend_names[display_names[name]] for name in names}
    legend_placement, legend_cols, legend_rows = _legend_layout(
        [legend_names[name] for name in names]
    )
    if right and show_legend:
        # One legend per y-axis; below the plot only when none fits inside it.
        on_right = [legend_names[name] for name in names if name in right]
        on_left = [legend_names[name] for name in names if name not in right]
        legend_placement = "outside" if legends_below else "inside-top-left"
    elif show_legend and legend_loc != "auto":
        legend_placement = (
            "outside" if legend_loc == "below" else corner(legend_loc, "left") or ""
        )

    dark = _detect_dark_terminal(theme)
    base_style = (
        "termseries.render.styles.dark" if dark else "termseries.render.styles.light"
    )
    if style_override:
        plt.style.use([base_style, style_override])
    else:
        plt.style.use(base_style)

    if figsize:
        width_in, height_in = figsize
    else:
        ratio_w, ratio_h = ratio
        width_in = 12.0
        height_in = width_in * (ratio_h / ratio_w)
    crowded_legend = show_legend and legend_placement == "outside"
    if crowded_legend:
        legend_cols = 2
        # Two-axis legends make their own room once they are measured.
        if figsize is None and not right:
            height_in += 0.45 * legend_rows + 0.5
    if color_cycle:
        cmap = matplotlib.colormaps[color_cycle]
        plt.rcParams["axes.prop_cycle"] = cycler(
            color=[cmap(i) for i in range(cmap.N)]
            if cmap.N <= 20
            else [cmap(x) for x in [i / 10 for i in range(10)]]
        )
    fig, ax = plt.subplots(
        figsize=(width_in, height_in), constrained_layout=not crowded_legend
    )
    try:
        _ds_map = {
            "step-pre": "steps-pre",
            "step-post": "steps-post",
            "step-mid": "steps-mid",
        }
        ds = _ds_map.get(line_style, "default")

        if mode in ("rank", "aligned", "ridge"):
            if mode == "rank":
                draw_rank(
                    ax,
                    series,
                    legend_names,
                    line_style,
                    rank_ties,
                    rank_one,
                    tz,
                    target_tz,
                    xlim,
                )
            elif mode == "aligned":
                draw_aligned(
                    ax, series, legend_names, align, aligned_values, value_unit, ds
                )
            else:
                draw_ridge(
                    ax, series, cycle, ridge_values, ridge_layout, target_tz, value_unit
                )
            ax.set_title(
                title if title is not None else f"{mode.title()} ({period_label})"
            )
            if show_legend and (mode != "ridge" or ridge_layout == "overlay"):
                ax.legend()
            buf = BytesIO()
            fig.savefig(buf, format="png", dpi=save_dpi or "figure")
            return buf.getvalue()

        spec = prepare_chart(
            series,
            mode,
            target_tz,
            tz,
            value_unit,
            interval_label,
            cycle,
            cycle_count,
            right=right,
            right_unit=right_unit,
            baseline=baseline,
        )
        # The right axis gets its own Axes; colors continue the shared cycle so
        # that no two series look alike, whichever axis they belong to.
        ax_right = ax.twinx() if spec.right else None
        colors = (
            plt.rcParams["axes.prop_cycle"].by_key().get("color", [])
            if ax_right is not None
            else []
        )
        lines: list[Any] = []
        right_lines: list[Any] = []
        for index, (name, points) in enumerate(spec.series.items()):
            xs = [dt for dt, _ in points]
            if time_axis == "trading":
                assert trading_clock is not None
                xs = [
                    trading_clock.position(dt, sentinel=not math.isfinite(value))
                    for dt, value in points
                ]
            ys = [v for _, v in points]
            label = (
                f"{legend_names[names[0]]}/{legend_names[names[1]]}"
                if mode == "relative"
                else legend_names[name]
            )
            target = ax
            if ax_right is not None and name in spec.right:
                target = ax_right
            n = len(xs)
            (line,) = target.plot(
                xs,  # type: ignore[arg-type]
                ys,
                label=label,
                marker="o" if n <= 100 else None,
                markersize=max(2, 8 - n // 15),
                drawstyle=ds,
                **({"color": colors[index % len(colors)]} if colors else {}),
            )
            lines.append(line)
            if target is not ax:
                right_lines.append(line)
        ax.set_yscale(spec.scale)
        if ax_right is not None:
            ax_right.set_yscale(spec.scale)
            ax_right.set_ylabel(spec.right_ylabel or "")
            ax_right.grid(False)

        if time_axis == "trading":
            assert trading_clock is not None
            ax.set_xticks(*trading_clock.ticks(8, target_tz))
            left, right_edge = (
                (trading_clock.position(dt, sentinel=True) for dt in xlim)
                if xlim
                else (0, trading_clock.position(trading_clock.end, sentinel=True))
            )
            # A single observation has no extent to set as limits.
            if right_edge > left:
                ax.set_xlim(left, right_edge)
        else:
            format_time_axis(ax, xlim, target_tz, mode, cycle)
        is_stock = value_unit == "USD"
        title_labels = {
            "absolute": "Close" if is_stock else "",
            "indexed": "Indexed",
            "log": "Close (log)" if is_stock else "Log",
            "drawdown": "Drawdown",
            "returns": f"{interval_label} Returns",
            "relative": f"{names[0]}/{names[1]}" if mode == "relative" else "",
            "cumulative": "Cumulative",
            "delta": f"{interval_label} Delta",
            "seasonal": "Seasonal",
        }
        if title is not None:
            ax.set_title(title)
        else:
            prefix = title_labels.get(mode, "")
            if len(names) <= 3 and all(
                len(display_names[name]) <= 24 for name in names
            ):
                names_str = ", ".join(display_names[name] for name in names)
            else:
                names_str = f"{len(names)} series"
            if shared_prefix and names_str.endswith(" series"):
                names_str += f", {shared_prefix}*"
            if prefix:
                ax.set_title(f"{prefix} ({period_label}): {names_str}")
            else:
                ax.set_title(f"{names_str} ({period_label})")
        ax.set_xlabel(f"Trading time ({tz})" if time_axis == "trading" else spec.xlabel)
        ax.set_ylabel(spec.ylabel)
        legend: Any = None
        legends: list[Any] = []
        dates_rotated = False
        if show_legend and ax_right is not None:
            # Each y-axis has its own legend, titled with its unit; the twin axes
            # are drawn on top, so they hold both.
            if legends_below and not _xtick_labels_fit_horizontally(fig, ax):
                # Rotate the dates first: the legends go below whatever they need.
                fig.autofmt_xdate()
                dates_rotated = True
            placed = place_axis_legends(
                fig,
                ax_right,
                [
                    ([ln for ln in lines if ln not in right_lines], spec.ylabel),
                    (right_lines, spec.right_ylabel or ""),
                ],
                below=bool(legends_below),
                grow=figsize is None,
                locations=(legend_loc, right_legend_loc),
            )
            if placed is None:
                # No spot inside covers little enough data: draw it all again
                # with room below the plot.
                return _render_png(**{**options, "legends_below": True})
            legends = placed
        elif show_legend:
            legend = place_legend(fig, ax, legend_placement, legend_cols, legend_rows)
        if not dates_rotated and not _xtick_labels_fit_horizontally(fig, ax):
            fig.autofmt_xdate()

        return _save_png(
            fig, save_dpi, width_in, legends or legend if crowded_legend else None
        )
    finally:
        plt.close(fig)


def _save_png(
    fig: Figure, save_dpi: float | None, width_in: float, legend: Any
) -> bytes:
    buf = BytesIO()
    _save_dpi: float | str
    if save_dpi is not None:
        _save_dpi = save_dpi
    elif sys.stdout.isatty():
        px_width = _terminal_pixel_width()
        _save_dpi = px_width / width_in if px_width else "figure"
    else:
        _save_dpi = "figure"
    if legend is not None and save_dpi is None:
        # The fixed height/margin heuristics above are an estimate; grow the
        # canvas to whatever the legend actually needs instead of clipping it.
        fig.savefig(
            buf,
            format="png",
            dpi=_save_dpi,
            bbox_inches="tight",
            bbox_extra_artists=legend if isinstance(legend, list) else [legend],
        )
    else:
        fig.savefig(buf, format="png", dpi=_save_dpi)
    return buf.getvalue()
