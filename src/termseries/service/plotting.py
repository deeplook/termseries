"""Draw stored series to a PNG whose path follows from the request."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from threading import Lock
from typing import Any

from termseries.chart.modes.seasonal import prepare_seasonal
from termseries.chart.preparation import RIGHT_AXIS_MODES, axes_by_unit
from termseries.service import plain_errors
from termseries.service.store import Store, digest, readable, select
from termseries.timeseries.periods import resolve_tz
from termseries.types import Mode, TimeSeries

# Matplotlib is not thread-safe, and an MCP server runs tools in threads.
_DRAWING = Lock()
_SUMMARIZED = 10
_SIZES = range(100, 4001)


@dataclass(frozen=True)
class PlotResult:
    path: str
    width: int
    height: int
    mode: str
    series: list[str]
    summary: str
    warnings: list[str]


def plot(
    store: Store,
    references: Sequence[str],
    *,
    series: Sequence[str] | None = None,
    mode: str = "absolute",
    width: int = 1200,
    height: int = 400,
    theme: str = "light",
    title: str | None = None,
    right: Sequence[str] | None = None,
    right_unit: str | None = None,
    baseline: str | None = None,
    cycle: str | None = None,
    align: Mapping[str, str] | None = None,
    aligned_values: str | None = None,
    ridge_values: str | None = None,
    ridge_layout: str | None = None,
    rank_one: str | None = None,
    rank_ties: str | None = None,
) -> PlotResult:
    """Draw the series of *references* in one chart. Never fetches."""
    from termseries import cli
    from termseries.cli.config import _configure_mode
    from termseries.render.figure import figure_inches

    modes = [item.value for item in Mode]
    if mode not in modes:
        raise ValueError(f"Unknown mode {mode!r}. Use {', '.join(modes)}.")
    if theme not in ("light", "dark"):
        raise ValueError("theme must be light or dark.")
    if width not in _SIZES or height not in _SIZES:
        raise ValueError("width and height must be between 100 and 4000 pixels.")
    chosen = select(store, references, series)
    zones = {dataset.tz for dataset in chosen.datasets}
    tz = zones.pop() if len(zones) == 1 else "UTC"
    options = {
        "baseline": baseline,
        "cycle": cycle,
        "align": [f"{name}={stamp}" for name, stamp in (align or {}).items()],
        "aligned_values": aligned_values,
        "ridge_values": ridge_values,
        "ridge_layout": ridge_layout,
        "rank_one": rank_one,
        "rank_ties": rank_ties,
        "right": list(right or ()),
        "right_unit": right_unit,
    }
    with plain_errors():
        if cycle is not None:
            cli._validate_cycle(cycle)
        chart = _configure_mode(Mode(mode), tz=tz, **options)  # type: ignore[arg-type]

    warnings: list[str] = []
    names = list(chosen.series)
    unit, right_names, right_label = _axes(
        names, chosen.units, mode, chart.right, chart.right_unit, warnings
    )
    data = chosen.series
    render: dict[str, Any] = {
        "mode": mode,
        "baseline": chart.baseline,
        "tz": tz,
        "theme": theme,
        "title": title,
        "value_unit": unit,
        "right": right_names,
        "right_unit": right_label,
        "cycle": chart.cycle,
        "align": dict(chart.align),
        "aligned_values": chart.aligned_values,
        "rank_ties": chart.rank_ties,
        "rank_one": chart.rank_one,
        "ridge_values": chart.ridge_values,
        "ridge_layout": chart.ridge_layout,
    }
    intervals = {dataset.interval for dataset in chosen.datasets}
    if len(intervals) == 1:
        render["interval_label"] = intervals.pop()
    if mode == "seasonal":
        data, render["cycle_count"] = prepare_seasonal(
            data, chart.cycle or "year", tz=resolve_tz(tz)
        )
        if len(data) == len(chosen.series):
            warnings.append("The data spans a single cycle, so nothing overlaps.")
        stamps = [stamp for points in data.values() for stamp, _ in points]
        if len(stamps) >= 2:
            render["xlim"] = (min(stamps), max(stamps))
    periods = list(dict.fromkeys(dataset.period for dataset in chosen.datasets))
    with _DRAWING:
        png = cli._render_png(
            data,
            (width, height),
            periods[0] if len(periods) == 1 else "several periods",
            figsize=figure_inches(width, height),
            save_dpi=100,
            **render,
        )
    request = {
        "references": list(dict.fromkeys(references)),
        "series": names,
        "mode": mode,
        "size": [width, height],
        "theme": theme,
        "title": title,
        **options,
    }
    name = f"{readable('-'.join(names), 60)}_{mode}_{digest(request)}"
    path = store.save_chart(name, png)
    return PlotResult(
        path=str(path),
        width=width,
        height=height,
        mode=mode,
        series=names,
        summary=summarize(chosen.series, chosen.units),
        warnings=warnings,
    )


def _axes(
    names: list[str],
    units: Mapping[str, str],
    mode: str,
    right: tuple[str, ...],
    right_unit: str | None,
    warnings: list[str],
) -> tuple[str, tuple[str, ...], str | None]:
    """Choose the unit labels, with an axis each for series in two units."""
    unknown = [name for name in right if name not in names]
    if unknown:
        raise ValueError(f"Right-axis series not found: {', '.join(unknown)}.")
    if right:
        left = [units[name] for name in names if name not in right] or ["value"]
        return left[0], right, right_unit or units[right[0]]
    if mode in RIGHT_AXIS_MODES:
        split = axes_by_unit(names, units)
        if split is not None:
            left_unit, other, split_names = split
            return left_unit, split_names, other
        if len(set(units.values())) > 2:
            warnings.append(
                "The series have more than two units but share one y-axis. "
                "Choose some for the right axis or plot them separately."
            )
            return "value", (), None
    return units[names[0]], (), None


def _number(value: float) -> str:
    return f"{value:.6g}"


def summarize(series: Mapping[str, TimeSeries], units: Mapping[str, str]) -> str:
    """Say what each series did, from the observations and not from the mode."""
    lines = []
    for name, points in list(series.items())[:_SUMMARIZED]:
        (start, first), (end, last) = points[0], points[-1]
        change = f", {(last / first - 1) * 100:+.2f}%" if first > 0 else ""
        unit = "" if units[name] == "value" else f" {units[name]}"
        lines.append(
            f"{name}: {_number(first)} to {_number(last)}{unit}{change} "
            f"({start:%Y-%m-%d} to {end:%Y-%m-%d}, {len(points)} observations)."
        )
    if len(series) > _SUMMARIZED:
        lines.append(f"{len(series) - _SUMMARIZED} more series are not listed.")
    return " ".join(lines)
