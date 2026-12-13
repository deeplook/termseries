"""Portable, offline control surface using the existing Python chart semantics."""

from __future__ import annotations

import json
import shlex
from html import escape
from itertools import product
from pathlib import Path
from typing import Any

from termseries.period import resolve_tz
from termseries.seasonal import count_cycles, wrap_series
from termseries.types import ColorCycle, LineStyle, Mode, TimeSeries


def prepare_view(
    series: dict[str, TimeSeries],
    ratio: tuple[int, int],
    period: str,
    settings: dict[str, Any],
) -> dict[str, Any]:
    """Prepare exactly one numerical configuration, shared by live/offline viewers."""
    from termseries.browser import build_figure

    settings = dict(settings)
    mode = settings.get("mode", "absolute")
    data = series
    if mode == "seasonal":
        cycle = settings.get("cycle") or "year"
        settings["cycle"] = cycle
        data = wrap_series(series, cycle, tz=resolve_tz(settings.get("tz", "UTC")))
        settings["cycle_count"] = count_cycles(
            series, cycle, tz=resolve_tz(settings.get("tz", "UTC"))
        )
    figure = build_figure(data, ratio, period, **settings)
    figure.layout.template = None
    prepared: dict[str, Any] = json.loads(figure.to_json())
    sources = []
    for index, trace in enumerate(prepared["data"]):
        label = trace.get("name", "")
        if mode == "relative":
            owners = list(series)
        elif mode == "rank":
            owners = [trace.get("legendgroup", "")]
        else:
            if mode == "ridge" and not label:
                label = prepared["data"][index + 1].get("name", "")
            owners = [
                name
                for name in series
                if label == escape(name) or label.startswith(escape(name) + " (")
            ]
            owners = sorted(owners, key=len, reverse=True)[:1]
        sources.append(owners)
    prepared["viewer_sources"] = sources
    prepared["viewer_color_indices"] = [
        index
        if mode == "seasonal"
        else (list(series).index(owners[0]) if owners else 0)
        for index, owners in enumerate(sources)
    ]
    return prepared


def render_viewer(
    series: dict[str, TimeSeries],
    ratio: tuple[int, int],
    period: str,
    options: dict[str, Any],
) -> str:
    """Embed prepared views once per supported numerical configuration.

    No server, CDN, or JavaScript reimplementation of numerical methods is used.
    The range control zooms loaded observations rather than refetching/rebasing.
    """
    from termseries.browser import _TICKS, require_plotly

    require_plotly()
    cycles = list(
        dict.fromkeys([options.get("cycle") or "year", "year", "quarter", "1w", "90d"])
    )
    views = {}
    errors = {}
    base = {
        k: v
        for k, v in options.items()
        if k
        not in (
            "cycle",
            "cycle_count",
            "xlim",
            "live",
            "source",
            "source_inputs",
            "snapshot",
            "reload_interval",
        )
    }
    for mode in [] if options.get("live") else list(Mode):
        configurations: list[dict[str, Any]] = [{}]
        if mode.value == "ridge":
            configurations = [
                {"cycle": c, "ridge_values": v, "ridge_layout": layout}
                for c, v, layout in product(
                    cycles, ("raw", "returns", "delta"), ("stacked", "overlay")
                )
            ]
        elif mode.value == "seasonal":
            configurations = [{"cycle": c} for c in cycles]
        elif mode.value == "rank":
            configurations = [
                {"rank_ties": t, "line_style": s}
                for t, s in product(
                    ("dashed", "curved"),
                    ("linear", "step-pre", "step-post", "step-mid"),
                )
            ]
        elif mode.value == "aligned":
            configurations = [{"aligned_values": v} for v in ("raw", "indexed")]
        for config in configurations:
            key = json.dumps(
                [
                    mode.value,
                    *[
                        config.get(k, "")
                        for k in (
                            "cycle",
                            "ridge_values",
                            "ridge_layout",
                            "rank_ties",
                            "line_style",
                            "aligned_values",
                        )
                    ],
                ],
                separators=(",", ":"),
            )
            settings = {**base, **config, "mode": mode.value}
            try:
                views[key] = prepare_view(series, ratio, period, settings)
            except (ValueError, RuntimeError) as exc:
                errors[key] = str(exc)
    live = bool(options.get("live"))
    source = options.get("source", "yahoo")
    source_inputs = options.get("source_inputs", list(series))
    initial = {
        "reload_interval": options.get("reload_interval", 0),
        "snapshot": options.get("snapshot"),
        "inputs": ", ".join(source_inputs)
        if source == "yahoo"
        else shlex.join(source_inputs),
        "mode": options.get("mode", "absolute"),
        "colors": options.get("color_cycle", "tab10"),
        "series": ", ".join(series),
        "cycle": options.get("cycle") or "year",
        "ridge_values": options.get("ridge_values", "raw"),
        "ridge_layout": options.get("ridge_layout", "stacked"),
        "rank_ties": options.get("rank_ties", "dashed"),
        "line_style": options.get("line_style", "linear"),
        "aligned_values": options.get("aligned_values", "indexed"),
        "rank_one": options.get("rank_one", "top"),
        "theme": options.get("theme", "auto"),
        "legend": options.get("show_legend", True),
        "legend_clicks": "curve",
    }

    # Escape script delimiters in untrusted names, titles, error text and data.
    def safe(value: Any) -> str:
        return (
            json.dumps(value, allow_nan=False)
            .replace("<", "\\u003c")
            .replace(">", "\\u003e")
            .replace("&", "\\u0026")
        )

    from plotly.offline import get_plotlyjs  # type: ignore[import-untyped]

    controls = "".join(
        f'<option value="{m.value}">{m.value.title()}</option>' for m in Mode
    )
    from matplotlib import colormaps
    from matplotlib.colors import to_hex

    palettes = {
        choice.value: [
            to_hex(colormaps[choice.value](i)) for i in range(colormaps[choice.value].N)
        ]
        for choice in ColorCycle
    }
    color_options = "".join(f"<option>{choice.value}</option>" for choice in ColorCycle)
    cycle_options = "".join(f"<option>{escape(c)}</option>" for c in cycles)
    template = (
        Path(__file__)
        .with_name("viewer.html")
        .read_text(encoding="utf-8")
        .replace("<!--COLORS-->", color_options)
    )
    ticks = _TICKS.replace("const chart = document.getElementById('{plot_id}');", "")
    ticks = ticks.replace(
        "new ResizeObserver(() => ticks()).observe(chart);",
        "const observer = new ResizeObserver(() => ticks()); observer.observe(chart);",
    )
    template = template.replace(
        "/*TICKS*/",
        "function installTicks(chart) {"
        + ticks
        + "\nreturn () => observer.disconnect();}",
    )
    return (
        template.replace(
            "<!--PLOTLY-->", "<script>" + str(get_plotlyjs()) + "</script>"
        )
        .replace("<!--MODES-->", controls)
        .replace("<!--CYCLES-->", cycle_options)
        .replace(
            "/*PAYLOAD*/",
            "const views="
            + safe(views)
            + ";const errors="
            + safe(errors)
            + ";const initial="
            + safe(initial)
            + ";const palettes="
            + safe(palettes)
            + ";const live="
            + safe(live)
            + ";const source="
            + safe(source)
            + ";const sourceInputs="
            + safe(source_inputs)
            + ";const seriesNames="
            + safe(list(series))
            + ";",
        )
    )


def select_view(
    data: dict[str, TimeSeries], state: dict[str, Any]
) -> tuple[dict[str, TimeSeries], dict[str, Any]]:
    """Validate live controls before passing selections to the chart builder."""
    included = state.get("included", list(data))
    if (
        not isinstance(included, list)
        or not included
        or any(not isinstance(name, str) or name not in data for name in included)
    ):
        raise ValueError("Select at least one loaded series for calculations.")
    selected = {name: points for name, points in data.items() if name in included}
    allowed = {
        "mode",
        "cycle",
        "ridge_values",
        "ridge_layout",
        "rank_ties",
        "line_style",
        "aligned_values",
    }
    settings = {key: value for key, value in state.items() if key in allowed}
    if any(not isinstance(value, str) for value in settings.values()):
        raise ValueError("View settings must be strings.")
    if settings.get("mode", "absolute") not in {mode.value for mode in Mode}:
        raise ValueError("Unknown chart mode.")
    if settings.get("line_style", "linear") not in {style.value for style in LineStyle}:
        raise ValueError("Unknown line style.")
    return selected, settings
