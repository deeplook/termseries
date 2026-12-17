"""Specialized Plotly traces, hover data and axes."""

from __future__ import annotations

import math
from datetime import datetime, timezone, tzinfo
from html import escape
from typing import Any

from termseries.types import TimeSeries


def rank_figure(
    go: Any,
    series: dict[str, TimeSeries],
    color_cycle: str,
    layout: dict[str, Any],
    line_style: str,
    rank_ties: str,
    rank_one: str,
    xlim: tuple[datetime, datetime] | None,
) -> Any:
    from matplotlib import colormaps
    from matplotlib.colors import to_hex

    from termseries.chart.modes.rank import prepare_rank

    ranked, segments, limits = prepare_rank(series, line_style, rank_ties, rank_one)
    fig = go.Figure()
    palette = colormaps[color_cycle]
    for index, (name, (rank_times, lanes, ranks)) in enumerate(ranked.items()):
        fig.add_trace(
            go.Scatter(
                x=[dt.astimezone(timezone.utc).isoformat() for dt in rank_times],
                y=[v if math.isfinite(v) else None for v in lanes],
                customdata=[v if math.isfinite(v) else None for v in ranks],
                name=escape(name),
                mode="markers",
                legendgroup=name,
                connectgaps=False,
                line={"shape": "hv", "color": to_hex(palette(index % palette.N))},
                marker={
                    "size": 8 + 2 * (len(series) - index),
                    "color": to_hex(palette(index % palette.N)),
                    "symbol": (
                        "circle-open",
                        "square-open",
                        "triangle-up-open",
                        "diamond-open",
                        "triangle-down-open",
                        "cross-open",
                        "x-open",
                    )[index % 7],
                },
                hovertemplate=(
                    "%{x}<br>Rank %{customdata}<extra>%{fullData.name}</extra>"
                ),
            )
        )
        path_x = []
        path_y = []
        for start, low, end, high in segments[name]:
            path_x.extend([start.isoformat(), end.isoformat(), None])
            path_y.extend([low, high, None])
        fig.add_trace(
            go.Scatter(
                x=path_x,
                y=path_y,
                mode="lines",
                line={"color": to_hex(palette(index % palette.N)), "width": 2},
                legendgroup=name,
                showlegend=False,
                name=escape(name),
                hovertemplate=(
                    "Connection between observations<extra>%{fullData.name}</extra>"
                ),
                connectgaps=False,
            )
        )
    fig.update_layout(
        **layout,
        hovermode="x unified",
        xaxis={
            "type": "date",
            "title": "Time (UTC)",
            "showticklabels": True,
            "showgrid": False,
            "showline": False,
            "zeroline": False,
            "ticks": "",
        },
        yaxis={
            "range": limits,
            "tickmode": "linear",
            "tick0": 1,
            "dtick": 1,
            "title": "Rank (1 = highest)",
            "showticklabels": True,
            "showgrid": True,
            "gridcolor": "rgba(128,128,128,0.22)",
            "gridwidth": 1,
            "showline": False,
            "zeroline": False,
            "ticks": "",
        },
    )
    if xlim is not None:
        fig.update_xaxes(range=[dt.isoformat() for dt in xlim])
    return fig


def aligned_figure(
    go: Any,
    series: dict[str, TimeSeries],
    color_cycle: str,
    layout: dict[str, Any],
    align: dict[str, datetime] | None,
    aligned_values: str,
    value_unit: str,
    line_style: str,
) -> Any:
    from termseries.chart.modes.aligned import alignment_labels, prepare_aligned

    aligned, unit_label, aligned_unit = prepare_aligned(
        series, align, aligned_values, value_unit
    )
    alignment_info = alignment_labels(series, align, aligned_values)
    fig = go.Figure()
    from matplotlib import colormaps
    from matplotlib.colors import to_hex

    palette = colormaps[color_cycle]
    for index, (name, (elapsed, observations)) in enumerate(aligned.items()):
        fig.add_trace(
            go.Scatter(
                x=elapsed,
                y=[v if math.isfinite(v) else None for v in observations],
                name=escape(name),
                mode="lines",
                connectgaps=False,
                line={
                    "color": to_hex(palette(index % palette.N)),
                    "shape": {
                        "linear": "linear",
                        "step-pre": "vh",
                        "step-post": "hv",
                        "step-mid": "hvh",
                    }[line_style],
                },
                meta=escape(alignment_info[name]),
                hovertemplate=(
                    f"{unit_label}: "
                    + "%{x:.3f}<br>%{y}<br>%{meta}<extra>%{fullData.name}</extra>"
                ),
            )
        )
    fig.add_vline(x=0, line_dash="dot")
    fig.update_layout(
        **layout,
        xaxis={"title": f"{unit_label} since event", "type": "linear"},
        yaxis={"title": escape(aligned_unit)},
    )
    return fig


def ridge_figure(
    go: Any,
    series: dict[str, TimeSeries],
    color_cycle: str,
    layout: dict[str, Any],
    cycle: str | None,
    ridge_values: str,
    ridge_layout: str,
    target_tz: tzinfo | None,
    value_unit: str,
) -> Any:
    from termseries.chart.modes.ridge import prepare_ridge

    curves, rows, ridge_unit = prepare_ridge(
        series, cycle, ridge_values, ridge_layout, target_tz, value_unit
    )
    from matplotlib import colormaps
    from matplotlib.colors import to_hex

    palette = colormaps[color_cycle]
    ridge_colors = {
        name: to_hex(palette(i % palette.N)) for i, name in enumerate(series)
    }
    fig = go.Figure()
    for label, row, ridge_x, ridge_y, density in curves:
        fig.add_trace(
            go.Scatter(
                x=ridge_x,
                y=[row] * len(ridge_x),
                mode="lines",
                line={"width": 0},
                showlegend=False,
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=ridge_x,
                y=ridge_y,
                name=escape(label),
                line={"color": ridge_colors[label.rsplit(" (", 1)[0]]},
                mode="lines",
                fill="tonexty",
                opacity=0.6,
                customdata=density,
                hovertemplate=(
                    "%{x}<br>Relative density: %{customdata:.3f}"
                    "<extra>%{fullData.name}</extra>"
                ),
            )
        )
    fig.update_layout(
        **layout,
        xaxis={"title": escape(ridge_unit)},
        yaxis={
            "tickvals": list(range(len(rows))),
            "ticktext": [escape(row) for row in rows],
            "title": "Period (peak-normalized density)",
        },
    )
    return fig
