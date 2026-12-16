"""Plotly figure construction and time-series traces."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from html import escape
from typing import Any, cast

from termseries.browser.modes import aligned_figure, rank_figure, ridge_figure
from termseries.chart import prepare_chart, validate_data
from termseries.period import resolve_tz
from termseries.seasonal import SECONDS_PER_WEEK, parse_cycle
from termseries.trading_time import TradingClock
from termseries.types import TimeSeries

# Room right of the plot for the second axis (labels, title) and a legend beside it.
RIGHT_AXIS_MARGIN = 220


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
) -> Any:
    """Build a figure without network I/O; inputs already have gap/cycle processing.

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
    )
    # Reuse the project's existing categorical palettes exactly.
    from matplotlib import colormaps
    from matplotlib.colors import to_hex

    cmap = colormaps[color_cycle]
    colors = [to_hex(cmap(i)) for i in range(cmap.N)]
    fig = go.Figure()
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
        # Dense traces drop markers, which would hide a point between two gaps.
        lone = _lone_points(ys) if len(xs) > 100 else []
        fig.add_trace(
            go.Scatter(
                x=trace_x,
                y=[v if math.isfinite(v) else None for v in ys],
                name=escape(f"{name} (right)" if name in spec.right else name),
                yaxis="y2" if name in spec.right else "y",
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
                hovertemplate="%{customdata}<br>%{y}<extra>%{fullData.name}</extra>",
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
        # The default legend sits right of the plot area, on top of the second
        # axis's labels and title: anchor it to the container's edge instead.
        layout["legend"] = {"xref": "container", "x": 1, "xanchor": "right"}
    fig.update_layout(
        **layout,
        autosize=True,
        margin={
            "l": 65,
            "r": RIGHT_AXIS_MARGIN if spec.right else 25,
            "t": 65,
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
