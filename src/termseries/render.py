"""Chart rendering and output dispatch."""

from __future__ import annotations

import hashlib
import math
import re
import sys
from collections.abc import Sequence
from datetime import datetime, timedelta, tzinfo
from io import BytesIO
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use(
    "Agg"
)  # headless: never touch a GUI toolkit (e.g. missing Tk on Windows)

import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from cycler import cycler  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

from termseries.chart import (  # noqa: F401
    _TRANSFORMS,
)
from termseries.chart import (
    _transform_cumulative as _transform_cumulative,
)
from termseries.chart import (
    _transform_delta as _transform_delta,
)
from termseries.chart import (
    _transform_drawdown as _transform_drawdown,
)
from termseries.chart import (
    _transform_indexed as _transform_indexed,
)
from termseries.chart import (
    _transform_returns as _transform_returns,
)
from termseries.period import resolve_tz
from termseries.seasonal import SECONDS_PER_WEEK, WEEKDAY_NAMES, parse_cycle
from termseries.terminal import (
    _copy_to_clipboard,
    _detect_dark_terminal,
    _is_docker,
    _is_ghostty,
    _is_iterm2,
    _is_kitty,
    _is_sixel_terminal,
    _is_ssh_session,
    _png_dimensions,
    _print_iterm2_png,
    _print_kitty_png,
    _print_sixel_png,
    _terminal_pixel_width,
)
from termseries.types import TimeSeries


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


def _display_series_name(name: str) -> str:
    """Shorten long display names for titles and legends."""
    raw = name.strip()
    if not raw:
        return raw

    label = raw.replace("-", " ")
    if len(label) > 42:
        return f"{label[:39].rstrip()}..."
    return label


def _legend_layout(display_names: Sequence[str]) -> tuple[str, int, int]:
    """Return ``(placement, cols, rows)`` for legend placement."""
    if not display_names:
        return ("best", 1, 1)
    max_len = max(len(name) for name in display_names)
    count = len(display_names)

    if count == 1:
        return ("inside-top-left", 1, 1)

    if count <= 4 and max_len <= 24:
        cols = min(4, max(1, count))
        return ("best", cols, 1)

    if count <= 8 and max_len <= 16:
        cols = 1
        rows = math.ceil(count / cols)
        return ("inside-left", cols, rows)

    cols = 2
    rows = math.ceil(count / cols)
    return ("outside", cols, rows)


_FILENAME_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _auto_output_filename(
    series_names: Sequence[str], period: str, ratio: tuple[int, int]
) -> str:
    """Build a readable auto-output filename that stays within path limits."""
    names = [
        _FILENAME_UNSAFE.sub("_", n.strip().upper()) for n in series_names if n.strip()
    ]
    names_part = "-".join(names[:6])
    if len(names) > 6:
        names_part += f"-plus{len(names) - 6}"
    if len(names_part) > 120:
        digest = hashlib.sha1(names_part.encode("utf-8")).hexdigest()[:10]
        names_part = f"{names_part[:96].rstrip('-')}-h{digest}"
    w, h = ratio
    return f"termseries_{names_part}_{period}_{w}x{h}.png"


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
    mode : str
        Chart mode (absolute, indexed, log, drawdown, returns, relative,
        cumulative, delta).
    value_unit : str
        Unit label for the y-axis (e.g. "USD", "C"). Defaults to "USD".
    style_override : Path | None
        Extra .mplstyle file layered on top of the base theme.
    """
    # Resolve target timezone for x-axis display
    target_tz = resolve_tz(tz)

    names = list(series.keys())
    if not names:
        raise ValueError("No data series provided. Pass at least one series.")
    display_names = {_name: _display_series_name(_name) for _name in names}
    legend_placement, legend_cols, legend_rows = _legend_layout(
        [display_names[name] for name in names]
    )

    dark = _detect_dark_terminal(theme)
    base_style = "termseries.dark" if dark else "termseries.light"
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
    if show_legend and legend_placement == "outside":
        legend_cols = 2
        if figsize is None:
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
        if mode == "rank":
            from termseries.rank import rank_segments, rank_series

            if rank_one not in ("top", "bottom"):
                raise ValueError("Rank one must be top or bottom.")
            ranked = rank_series(series)
            segments = rank_segments(ranked, line_style, rank_ties)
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
            ax.set_ylim(
                *(
                    (len(series) + 0.4, 0.6)
                    if rank_one == "top"
                    else (0.6, len(series) + 0.4)
                )
            )
            ax.set_axisbelow(True)
            ax.grid(False, axis="both", which="both")
            ax.grid(
                True, axis="y", which="major", color="gray", alpha=0.22, linewidth=0.7
            )
            for spine in ax.spines.values():
                spine.set_visible(False)
            ax.tick_params(axis="both", which="both", length=0, labelsize=10)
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
            ax.set_title(title if title is not None else f"Rank ({period_label})")
            if show_legend:
                ax.legend()
            buf = BytesIO()
            fig.savefig(buf, format="png", dpi=save_dpi or "figure")
            return buf.getvalue()
        if mode == "aligned":
            from termseries.aligned import align_series, alignment_labels, elapsed_unit

            aligned = align_series(series, align, aligned_values)
            alignment_info = alignment_labels(series, align, aligned_values)
            unit_label, days_per_unit = elapsed_unit(aligned)
            for name, (elapsed, observations) in aligned.items():
                ax.plot(
                    [day / days_per_unit for day in elapsed],
                    observations,
                    label=f"{display_names[name]}\n{alignment_info[name]}",
                    drawstyle={
                        "step-pre": "steps-pre",
                        "step-post": "steps-post",
                        "step-mid": "steps-mid",
                    }.get(line_style, "default"),
                )
            ax.axvline(0, color="gray", linestyle=":", linewidth=1)
            ax.set_xlabel(f"{unit_label} since event")
            ax.set_ylabel(
                "Index (baseline = 100)" if aligned_values == "indexed" else value_unit
            )
            ax.set_title(title if title is not None else f"Aligned ({period_label})")
            if show_legend:
                ax.legend()
            buf = BytesIO()
            fig.savefig(buf, format="png", dpi=save_dpi or "figure")
            return buf.getvalue()
        if mode == "ridge":
            from termseries.ridge import densities

            curves, rows = densities(
                series, cycle or "year", ridge_values, ridge_layout, target_tz
            )
            palette_colors = plt.rcParams["axes.prop_cycle"].by_key()["color"]
            ridge_colors = {
                name: palette_colors[i % len(palette_colors)]
                for i, name in enumerate(series)
            }
            for label, row, ridge_x, density in curves:
                ridge_y = [row + 1.2 * d for d in density]
                (line,) = ax.plot(
                    ridge_x,
                    ridge_y,
                    label=label,
                    color=ridge_colors[label.rsplit(" (", 1)[0]],
                )
                ax.fill_between(
                    ridge_x, row, ridge_y, color=line.get_color(), alpha=0.4
                )
            ax.set_yticks(range(len(rows)), rows)
            ax.set_xlabel(
                "Return (%)"
                if ridge_values == "returns"
                else f"Change ({value_unit})"
                if ridge_values == "delta"
                else value_unit
            )
            ax.set_ylabel("Period (each density normalized to its peak)")
            ax.set_title(title if title is not None else f"Ridge ({period_label})")
            if show_legend and ridge_layout == "overlay":
                ax.legend()
            buf = BytesIO()
            fig.savefig(buf, format="png", dpi=save_dpi or "figure")
            return buf.getvalue()
        _ds_map = {
            "step-pre": "steps-pre",
            "step-post": "steps-post",
            "step-mid": "steps-mid",
        }
        ds = _ds_map.get(line_style, "default")

        if mode == "relative":
            if len(names) != 2:
                raise ValueError(
                    "Relative mode requires exactly 2 series (e.g. AAPL MSFT)."
                )
            pts_a = series[names[0]]
            pts_b = series[names[1]]
            closes_a = {dt.astimezone(target_tz).date(): c for dt, c in pts_a}
            closes_b = {dt.astimezone(target_tz).date(): c for dt, c in pts_b}
            common = sorted(closes_a.keys() & closes_b.keys())
            if not common:
                raise RuntimeError(
                    f"No overlapping dates for {names[0]} and {names[1]}."
                )
            xs = common
            ys = [closes_a[d] / closes_b[d] for d in common]
            n = len(xs)
            marker = "o" if n <= 100 else None
            ms = max(2, 8 - n // 15)
            ax.plot(
                # matplotlib accepts date/datetime x-values at runtime, but its stubs
                # only type the numeric/array overloads.
                xs,  # type: ignore[arg-type]
                ys,
                label=f"{display_names[names[0]]}/{display_names[names[1]]}",
                marker=marker,
                markersize=ms,
                drawstyle=ds,
            )
        else:
            for name, points in series.items():
                xs = [dt.astimezone(target_tz) for dt, _ in points]
                ys = [close for _, close in points]
                transform = _TRANSFORMS.get(mode)
                if transform is not None:
                    xs, ys = transform(xs, ys)
                n = len(xs)
                marker = "o" if n <= 100 else None
                ms = max(2, 8 - n // 15)
                ax.plot(
                    # See the note above: date/datetime x-values are runtime-valid but
                    # untyped in matplotlib's stubs.
                    xs,  # type: ignore[arg-type]
                    ys,
                    label=display_names[name],
                    marker=marker,
                    markersize=ms,
                    drawstyle=ds,
                )
        if mode == "log":
            ax.set_yscale("log")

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
            elif (
                cycle_spec is not None
                and cycle_spec.duration_seconds == SECONDS_PER_WEEK
            ):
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
        ax.set_axisbelow(True)
        ax.grid(
            True,
            which="minor",
            axis="x",
            color="0.5",
            alpha=0.22,
            linewidth=0.7,
        )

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
            if prefix:
                ax.set_title(f"{prefix} ({period_label}): {names_str}")
            else:
                ax.set_title(f"{names_str} ({period_label})")
        tz_label = "UTC" if tz == "UTC" else "local" if tz == "local" else tz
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
            ax.set_xlabel(f"{position} ({tz_part}{count_str}{cycle_unit} overlaid)")
        else:
            ax.set_xlabel(f"Date ({tz_label})")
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
        ax.set_ylabel(ylabel.get(mode, value_unit))
        legend: Any = None
        if show_legend:
            if legend_placement == "outside":
                legend = ax.legend(
                    ncols=legend_cols,
                    loc="upper center",
                    bbox_to_anchor=(0.5, -0.32),
                    fontsize=max(7, 10 - legend_rows // 2),
                    frameon=True,
                )
                fig.subplots_adjust(bottom=min(0.52, 0.16 + 0.08 * legend_rows))
            elif legend_placement == "inside-top-left":
                ax.legend(
                    ncols=legend_cols,
                    loc="upper left",
                    bbox_to_anchor=(0.02, 0.98),
                    fontsize=9,
                    frameon=True,
                    borderaxespad=0.0,
                )
            elif legend_placement == "inside-left":
                ax.legend(
                    ncols=legend_cols,
                    loc="center left",
                    bbox_to_anchor=(0.02, 0.5),
                    fontsize=max(8, 10 - max(0, legend_rows - 4)),
                    frameon=True,
                    borderaxespad=0.0,
                )
            else:
                ax.legend(
                    ncols=legend_cols,
                    loc="best",
                    fontsize=max(8, 10 - max(0, legend_rows - 1)),
                    frameon=True,
                )
        if not _xtick_labels_fit_horizontally(fig, ax):
            fig.autofmt_xdate()

        buf = BytesIO()
        _save_dpi: float | str
        if save_dpi is not None:
            _save_dpi = save_dpi
        elif sys.stdout.isatty():
            px_width = _terminal_pixel_width()
            _save_dpi = px_width / width_in if px_width else "figure"
        else:
            _save_dpi = "figure"
        if crowded_legend and legend is not None and save_dpi is None:
            # The fixed height/margin heuristics above are an estimate; grow the
            # canvas to whatever the legend actually needs instead of clipping it.
            fig.savefig(
                buf,
                format="png",
                dpi=_save_dpi,
                bbox_inches="tight",
                bbox_extra_artists=[legend],
            )
        else:
            fig.savefig(buf, format="png", dpi=_save_dpi)
    finally:
        plt.close(fig)
    return buf.getvalue()


def _write_png_file(path: str, png: bytes) -> None:
    """Write *png* to *path*, raising a clean RuntimeError on I/O failure."""
    try:
        with open(path, "wb") as f:
            f.write(png)
    except OSError as exc:
        raise RuntimeError(f"Could not write to {path}: {exc}") from exc


def _output_png(
    png: bytes,
    series_names: list[str],
    ratio: tuple[int, int],
    period: str,
    *,
    copy: bool = False,
    output: str = "auto",
    protocol: str = "auto",
) -> None:
    """Handle output of rendered PNG: optional clipboard copy, inline display
    (Kitty TGP / iTerm2 / Sixel), named file write, or raw stdout.

    Parameters
    ----------
    output:
        "auto"   — inline if terminal supports it, else auto-named file (default)
        "inline" — force inline; warn and fall back to file if no protocol detected
        "-"      — write raw PNG bytes to stdout (no terminal escapes)
        other    — write PNG to this path
    protocol:
        "auto"   — detect from terminal environment (default)
        "kitty"  — Kitty Terminal Graphics Protocol
        "iterm2" — iTerm2 OSC 1337 Inline Images Protocol
        "sixel"  — Sixel graphics
    """
    import warnings

    if copy:
        _copy_to_clipboard(png)
        w, h = _png_dimensions(png)
        msg = f"Plot ({w}x{h}) copied to clipboard."
        if _is_docker():
            msg += " (Docker container -- may not reach your local clipboard)"
        elif _is_ssh_session():
            msg += " (remote machine -- may not reach your local clipboard)"
        print(msg)

    # Raw stdout: binary PNG bytes, no terminal escapes
    if output == "-":
        sys.stdout.buffer.write(png)
        sys.stdout.buffer.flush()
        return

    # Named file
    if output not in ("auto", "inline"):
        _write_png_file(output, png)
        print(f"Wrote plot to {output}")
        return

    # --- Inline / auto logic ---

    def _emit_inline() -> bool:
        """Emit PNG inline using the resolved protocol. Returns False when protocol
        is 'auto' and no supported terminal is detected."""
        if not sys.stdout.isatty():
            return False
        if protocol == "kitty":
            _print_kitty_png(png)
        elif protocol == "iterm2":
            _print_iterm2_png(png)
        elif protocol == "sixel":
            _print_sixel_png(png)
        else:  # auto: run detection chain
            if _is_kitty() or _is_ghostty():
                _print_kitty_png(png)
            elif _is_iterm2():
                _print_iterm2_png(png)
            elif _is_sixel_terminal():
                _print_sixel_png(png)
            else:
                return False
        sys.stdout.flush()
        return True

    if output == "inline":
        if not _emit_inline():
            warnings.warn(
                "No inline protocol detected; falling back to file output.",
                stacklevel=2,
            )
            # fall through to auto-named file below
        else:
            return
    else:  # auto
        if protocol != "auto":
            # Explicit protocol: go inline only if auto-detection would have
            if _is_kitty() or _is_ghostty() or _is_iterm2() or _is_sixel_terminal():
                _emit_inline()
                return
            # else fall through to auto-named file
        else:
            if _emit_inline():
                return
            # else fall through to auto-named file
        print("No inline image protocol detected; saving plot to file.")

    # Auto-named file fallback
    out = _auto_output_filename(series_names, period, ratio)
    _write_png_file(out, png)
    print(f"Wrote plot to {out}")
