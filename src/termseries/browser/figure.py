"""Plotly figure construction and time-series traces."""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import datetime, timezone
from html import escape
from typing import Any, cast

from termseries.browser.modes import aligned_figure, rank_figure, ridge_figure
from termseries.chart.labels import strip_common_prefix
from termseries.chart.legends import INSET, choose_spots, spots
from termseries.chart.modes.seasonal import SECONDS_PER_WEEK, parse_cycle
from termseries.chart.preparation import prepare_chart, validate_data
from termseries.timeseries.periods import resolve_tz
from termseries.timeseries.trading import TradingClock
from termseries.types import TimeSeries

# Room right of the plot for the second axis's tick labels and title.
RIGHT_AXIS_MARGIN = 95


def require_plotly() -> Any:
    """Import the optional dependency only when browser rendering is requested."""
    try:
        import plotly.graph_objects as go  # type: ignore[import-untyped]
    except ImportError as exc:
        raise RuntimeError(
            "Install the browser extra: pip install 'termseries[browser]'"
        ) from exc
    return go


def _clock_meta(clock: TradingClock) -> dict[str, Any]:
    """What the tick script needs to invert trading coordinates on zoom."""
    return {
        "session_start": clock.start.isoformat(),
        "session_end": clock.end.isoformat(),
        "origin_offset": clock.origin_offset,
        "extent": clock.position(clock.end, sentinel=True),
        "closed": [[a.isoformat(), b.isoformat()] for a, b in clock.closed],
    }


def _lone_points(values: list[float]) -> list[bool]:
    """Flag finite values with no finite neighbor, which no line would show."""
    finite = [False, *map(math.isfinite, values), False]
    return [
        here and not before and not after
        for before, here, after in zip(finite, finite[1:], finite[2:], strict=False)
    ]


# Typical drawing size, used to turn legend text into plot fractions: the browser
# picks the real size later, so the choice below is an estimate.
_FIGURE_WIDTH = 1184


def _plot_fractions(
    plotted: dict[str, list[tuple[float, float]]],
    right: Sequence[str],
    scale: str,
    xlim: tuple[float, float] | None,
) -> list[list[tuple[float, float]]]:
    """Each series as points in plot fractions, as Plotly's autorange would draw."""

    def span(values: list[float], pad: float) -> tuple[float, float]:
        low, high = min(values), max(values)
        margin = (high - low) * pad or 0.5
        return low - margin, high + margin

    def value(y: float) -> float:
        if scale != "log":
            return y
        return math.log10(y) if y > 0 else math.nan

    finite_x = [x for points in plotted.values() for x, _ in points]
    low_x, high_x = xlim or (min(finite_x), max(finite_x))
    ranges = {}
    for on_right in (False, True):
        ys = [
            value(y)
            for name, points in plotted.items()
            if (name in right) == on_right
            for _, y in points
            if math.isfinite(value(y))
        ]
        if ys:
            ranges[on_right] = span(ys, 0.05)
    lines = []
    for name, points in plotted.items():
        low_y, high_y = ranges.get(name in right, (0.0, 1.0))
        lines.append(
            [
                (
                    (x - low_x) / ((high_x - low_x) or 1),
                    (value(y) - low_y) / ((high_y - low_y) or 1),
                )
                for x, y in points
            ]
        )
    return lines


def _axis_legends(
    spec: Any,
    labels: dict[str, str],
    theme: str,
    ratio: tuple[int, int],
    lines: list[list[tuple[float, float]]],
) -> dict[str, Any]:
    """One legend per y-axis, each titled with its unit.

    Each legend goes where it covers the least data, on its own side of the plot
    and on a translucent background, so the plot keeps its full width. If every
    spot covers noticeable data, both run horizontally in the band above the
    plot instead.
    """
    background = "rgba(17,17,17,0.75)" if theme == "dark" else "rgba(255,255,255,0.75)"
    frame = "rgba(200,200,200,0.6)" if theme == "dark" else "rgba(0,0,0,0.3)"
    groups = (
        (
            "legend",
            "left",
            spec.ylabel,
            [n for n in spec.series if n not in spec.right],
        ),
        ("legend2", "right", spec.right_ylabel or "", list(spec.right)),
    )
    plot_width = _FIGURE_WIDTH - 65 - RIGHT_AXIS_MARGIN
    plot_height = max(100.0, _FIGURE_WIDTH * ratio[1] / ratio[0] - 130)
    candidates = []
    for _, side, title, names in groups:
        entries = [labels[name] for name in names]
        width = (30 + 7.5 * max(len(title), *map(len, entries)) + 20) / plot_width
        height = (14 + 20 * (len(entries) + 1)) / plot_height
        candidates.append(spots(side, width, height))
    fits = all(first[3] - first[1] <= 1 - 2 * INSET for first, *_ in candidates)
    choice = choose_spots(lines, candidates) if fits else None
    legends: dict[str, Any] = {}
    for index, (key, side, title, _) in enumerate(groups):
        edge = 0.0 if side == "left" else 1.0
        if choice is None:
            place: dict[str, Any] = {
                "x": edge,
                "y": 1.02,
                "yanchor": "bottom",
                "orientation": "h",
            }
        else:
            x0, y0, x1, _ = candidates[index][choice[index]]
            place = {
                "x": x0 if side == "left" else x1,
                "y": y0,
                "yanchor": "bottom",
                "bgcolor": background,
                "bordercolor": frame,
                "borderwidth": 1,
            }
        legends[key] = {"title": {"text": escape(title)}, "xanchor": side, **place}
    return legends


def build_figure(
    series: dict[str, TimeSeries],
    ratio: tuple[int, int],
    period_label: str,
    *,
    mode: str = "absolute",
    color_cycle: str = "tab10",
    tz: str = "UTC",
    line_style: str = "linear",
    theme: str = "auto",
    value_unit: str = "USD",
    interval_label: str = "Daily",
    title: str | None = None,
    show_legend: bool = True,
    xlim: tuple[datetime, datetime] | None = None,
    cycle: str | None = None,
    cycle_count: int | None = None,
    align: dict[str, datetime] | None = None,
    aligned_values: str = "indexed",
    rank_ties: str = "dashed",
    rank_one: str = "top",
    ridge_values: str = "raw",
    ridge_layout: str = "stacked",
    right: tuple[str, ...] = (),
    right_unit: str | None = None,
    time_axis: str = "calendar",
    trading_clock: Any | None = None,
    baseline: str = "start",
) -> Any:
    """Build a figure without network I/O; inputs already have gap/cycle processing.

    With indexed mode, *baseline* accepts start, end or a YYYY-MM-DD date.
    *right* names series drawn against a second y-axis on the right, labelled
    with *right_unit* (default: *value_unit*); see :func:`prepare_chart`.
    """
    go = require_plotly()
    if time_axis not in ("calendar", "trading"):
        raise ValueError("Time axis must be calendar or trading.")
    if time_axis == "trading" and (
        trading_clock is None
        or mode in ("relative", "seasonal", "ridge", "rank", "aligned")
    ):
        raise ValueError("Verified sessions and a supported mode are required.")
    validate_data(series)
    if tz == "local":
        from tzlocal import get_localzone_name

        tz = get_localzone_name()
    target_tz = resolve_tz(tz)
    label = f"{interval_label} {mode}" if mode in ("returns", "delta") else mode.title()
    layout: dict[str, Any] = {
        "title": escape(title if title is not None else f"{label} ({period_label})"),
        "template": "plotly_dark" if theme == "dark" else "plotly_white",
        "showlegend": show_legend,
    }
    if mode == "rank":
        return rank_figure(
            go, series, color_cycle, layout, line_style, rank_ties, rank_one, xlim
        )
    if mode == "aligned":
        return aligned_figure(
            go,
            series,
            color_cycle,
            layout,
            align,
            aligned_values,
            value_unit,
            line_style,
        )
    if mode == "ridge":
        return ridge_figure(
            go,
            series,
            color_cycle,
            layout,
            cycle,
            ridge_values,
            ridge_layout,
            target_tz,
            value_unit,
        )
    layout["title"] = {"text": layout["title"]}
    if time_axis == "trading":
        assert trading_clock is not None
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
    # Legends drop the prefix all series share; hover text keeps the full name.
    labels, shared_prefix = strip_common_prefix(list(spec.series))
    if title is None and shared_prefix:
        layout["title"]["text"] += f" · {escape(shared_prefix)}*"
    # Reuse the project's existing categorical palettes exactly.
    from matplotlib import colormaps
    from matplotlib.colors import to_hex

    cmap = colormaps[color_cycle]
    colors = [to_hex(cmap(i)) for i in range(cmap.N)]
    fig = go.Figure()
    plotted: dict[str, list[tuple[float, float]]] = {}
    for index, (name, points) in enumerate(spec.series.items()):
        xs = [dt for dt, _ in points]
        ys = [v for _, v in points]
        hover = [
            escape(dt.astimezone(target_tz).strftime("%Y-%m-%d %H:%M:%S %Z %z"))
            for dt in xs
        ]
        if mode == "seasonal":
            hover = [
                escape(dt.astimezone(target_tz).strftime("%b %d %H:%M")) for dt in xs
            ]
        if time_axis == "trading":
            clock = cast(TradingClock, trading_clock)
            trace_x: list[float] | list[str] = [
                clock.position(dt, sentinel=not math.isfinite(v)) for dt, v in points
            ]
        else:
            trace_x = [
                dt.astimezone(timezone.utc).isoformat().replace("+00:00", "")
                for dt in xs
            ]
        plotted[name] = list(
            zip(
                (trace_x if time_axis == "trading" else [dt.timestamp() for dt in xs]),  # type: ignore[arg-type]
                ys,
                strict=True,
            )
        )
        # Dense traces drop markers, which would hide a point between two gaps.
        lone = _lone_points(ys) if len(xs) > 100 else []
        fig.add_trace(
            go.Scatter(
                x=trace_x,
                y=[v if math.isfinite(v) else None for v in ys],
                name=escape(labels[name]),
                yaxis="y2" if name in spec.right else "y",
                legend="legend2" if name in spec.right else "legend",
                mode="lines+markers" if len(xs) <= 100 or any(lone) else "lines",
                marker={"size": [6 if alone else 0 for alone in lone]}
                if any(lone)
                else {},
                connectgaps=False,
                line={
                    "shape": {
                        "linear": "linear",
                        "step-pre": "vh",
                        "step-post": "hv",
                        "step-mid": "hvh",
                    }[line_style],
                    "color": colors[index % len(colors)],
                },
                customdata=hover,
                hovertemplate="%{customdata}<br>%{y}<extra>"
                + (
                    escape(name)
                    if "%{" not in name and "<extra>" not in name
                    else "%{fullData.name}"
                )
                + "</extra>",
            )
        )
    cycle_spec = parse_cycle(cycle) if mode == "seasonal" and cycle else None
    trading_ticks = None
    if time_axis == "trading":
        assert trading_clock is not None
        trading_ticks = trading_clock.ticks(8, target_tz)
    if spec.right:
        layout["yaxis2"] = {
            "type": spec.scale,
            "title": escape(spec.right_ylabel or ""),
            "overlaying": "y",
            "side": "right",
            "showgrid": False,
        }
    if spec.right:
        if time_axis == "trading":
            limits = (
                tuple(trading_clock.position(dt, sentinel=True) for dt in xlim)
                if xlim and trading_clock
                else None
            )
        else:
            limits = tuple(dt.timestamp() for dt in xlim) if xlim else None
        layout.update(
            _axis_legends(
                spec,
                labels,
                theme,
                ratio,
                _plot_fractions(plotted, spec.right, spec.scale, limits),
            )
        )
    fig.update_layout(
        **layout,
        autosize=True,
        margin={
            "l": 65,
            "r": RIGHT_AXIS_MARGIN if spec.right else 25,
            "t": 95 if spec.right and layout["legend"].get("orientation") else 65,
            "b": 65,
        },
        xaxis=(
            {
                "type": "linear",
                "title": f"Trading time ({escape(tz)})",
                "tickmode": "array",
                "tickvals": trading_ticks[0],
                "ticktext": trading_ticks[1],
            }
            if trading_ticks is not None
            else {"type": "date", "title": escape(spec.xlabel)}
        ),
        yaxis={"type": spec.scale, "title": escape(spec.ylabel)},
        meta={
            "timezone": tz,
            "trading": time_axis == "trading",
            **(_clock_meta(trading_clock) if trading_clock else {}),
            "seasonal": mode == "seasonal",
            "cycle": cycle,
            "weekly": cycle_spec is not None
            and cycle_spec.duration_seconds == SECONDS_PER_WEEK,
            "duration": cycle_spec is not None and cycle_spec.kind == "duration",
            "origin": datetime(2000, 1, 1, tzinfo=target_tz).timestamp() * 1000,
        },
    )
    if xlim:
        if time_axis == "trading":
            assert trading_clock is not None
            fig.update_xaxes(
                range=[trading_clock.position(dt, sentinel=True) for dt in xlim]
            )
        else:
            fig.update_xaxes(
                range=[
                    dt.astimezone(timezone.utc).isoformat().replace("+00:00", "")
                    for dt in xlim
                ]
            )
    return fig
