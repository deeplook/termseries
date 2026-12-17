"""Portable, offline control surface using the existing Python chart semantics."""

from __future__ import annotations

import json
import shlex
from html import escape
from itertools import product
from typing import Any

from termseries.chart.choices import mode_choice, mode_choices, split_mode_choice
from termseries.chart.modes.seasonal import prepare_seasonal
from termseries.timeseries.periods import resolve_tz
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
    mode, baseline = split_mode_choice(settings.get("mode", "absolute"))
    if mode == "indexed":
        settings["mode"] = mode
        settings.setdefault("baseline", baseline)
    data = series
    if mode == "seasonal":
        cycle = settings.get("cycle") or "year"
        settings["cycle"] = cycle
        data, settings["cycle_count"] = prepare_seasonal(
            series, cycle, tz=resolve_tz(settings.get("tz", "UTC"))
        )
        settings.pop("xlim", None)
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


# Keep the offline configuration key in sync with viewer.js.
_VIEW_FIELDS = (
    "cycle",
    "ridge_values",
    "ridge_layout",
    "rank_ties",
    "line_style",
    "aligned_values",
)


def _offline_views(
    series: dict[str, TimeSeries],
    ratio: tuple[int, int],
    period: str,
    options: dict[str, Any],
    cycles: list[str],
) -> tuple[dict[str, Any], dict[str, str]]:
    """Precompute each distinct numerical view, recording unsupported combinations."""
    views = {}
    errors = {}
    base = {
        k: v
        for k, v in options.items()
        if k
        not in (
            "cycle",
            "baseline",
            "cycle_count",
            "xlim",
            "live",
            "source",
            "source_inputs",
            "snapshot",
            "reload_interval",
            "reload_minimum",
            "fetched_at",
        )
    }
    for choice in mode_choices(options.get("baseline", "start")):
        configurations: list[dict[str, Any]] = [{}]
        if choice == "ridge":
            configurations = [
                {"cycle": c, "ridge_values": v, "ridge_layout": layout}
                for c, v, layout in product(
                    cycles, ("raw", "returns", "delta"), ("stacked", "overlay")
                )
            ]
        elif choice == "seasonal":
            configurations = [{"cycle": c} for c in cycles]
        elif choice == "rank":
            configurations = [
                {"rank_ties": t, "line_style": s}
                for t, s in product(
                    ("dashed", "curved"),
                    ("linear", "step-pre", "step-post", "step-mid"),
                )
            ]
        elif choice == "aligned":
            configurations = [{"aligned_values": v} for v in ("raw", "indexed")]
        for config in configurations:
            key = json.dumps(
                [choice, *(config.get(k, "") for k in _VIEW_FIELDS)],
                separators=(",", ":"),
            )
            settings = {**base, **config, "mode": choice}
            try:
                views[key] = prepare_view(series, ratio, period, settings)
            except (ValueError, RuntimeError) as exc:
                errors[key] = str(exc)
    return views, errors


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
    from termseries.browser import require_plotly
    from termseries.browser.html import assemble_viewer

    require_plotly()
    cycles = list(
        dict.fromkeys([options.get("cycle") or "year", "year", "quarter", "1w", "90d"])
    )
    live = bool(options.get("live"))
    views, errors = (
        ({}, {}) if live else _offline_views(series, ratio, period, options, cycles)
    )
    source = options.get("source", "yahoo")
    source_inputs = options.get("source_inputs", list(series))
    initial = {
        "reload_interval": options.get("reload_interval", 0),
        "reload_minimum": options.get("reload_minimum", 0),
        "fetched_at": options.get("fetched_at"),
        "snapshot": options.get("snapshot"),
        "inputs": ", ".join(source_inputs)
        if source == "yahoo"
        else shlex.join(source_inputs),
        "mode": mode_choice(
            options.get("mode", "absolute"), options.get("baseline", "start")
        ),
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

    controls = "".join(
        f'<option value="{key}">{label}</option>'
        for key, label in mode_choices(options.get("baseline", "start")).items()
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
    payload = {
        "views": views,
        "errors": errors,
        "initial": initial,
        "palettes": palettes,
        "live": live,
        "source": source,
        "sourceInputs": source_inputs,
        "seriesNames": list(series),
    }
    declarations = "".join(
        f"const {name}={safe(value)};" for name, value in payload.items()
    )
    return assemble_viewer(controls, color_options, cycle_options, declarations)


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
    allowed = {"mode", *_VIEW_FIELDS}
    settings = {key: value for key, value in state.items() if key in allowed}
    if any(not isinstance(value, str) for value in settings.values()):
        raise ValueError("View settings must be strings.")
    mode, _ = split_mode_choice(settings.get("mode", "absolute"))
    if mode not in {item.value for item in Mode}:
        raise ValueError("Unknown chart mode.")
    if settings.get("line_style", "linear") not in {style.value for style in LineStyle}:
        raise ValueError("Unknown line style.")
    return selected, settings
