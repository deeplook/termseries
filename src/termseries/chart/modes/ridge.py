"""Shared density preparation for ridgeline charts."""

from __future__ import annotations

import math
from datetime import datetime, tzinfo
from typing import NamedTuple

import numpy as np

from termseries.chart.modes.seasonal import _label_and_ref, parse_cycle
from termseries.types import TimeSeries


def densities(
    data: dict[str, TimeSeries], cycle: str, values: str, layout: str, tz: tzinfo | None
) -> tuple[list[tuple[str, int, list[float], list[float]]], list[str]]:
    """Return peak-normalized Gaussian KDEs and row labels.

    Changes are computed before period grouping, and missing/nonfinite samples
    break adjacency. Singleton and constant groups use a finite fallback bandwidth.
    """
    if values not in ("raw", "returns", "delta") or layout not in (
        "stacked",
        "overlay",
    ):
        raise ValueError("Invalid ridge values or layout.")
    spec = parse_cycle(cycle)
    groups: list[tuple[str, str, list[float]]] = []
    period_starts: dict[str, datetime] = {}
    origin = min((dt for points in data.values() for dt, _ in points), default=None)
    for name, points in data.items():
        buckets: dict[str, list[float]] = {}
        previous = None
        ordered = sorted(points)
        for dt, value in ordered:
            current = value if math.isfinite(value) else None
            result = current
            if values != "raw":
                result = None
                if current is not None and previous is not None:
                    if values == "delta":
                        result = current - previous
                    elif previous != 0:
                        result = (current / previous - 1) * 100
            previous = current
            if result is not None and math.isfinite(result):
                label, _ = _label_and_ref(
                    dt.astimezone(tz),
                    origin.astimezone(tz) if origin is not None else dt.astimezone(tz),
                    spec,
                )
                period_starts[label] = min(period_starts.get(label, dt), dt)
                buckets.setdefault(label, []).append(result)
        groups.extend((name, label, samples) for label, samples in buckets.items())
    if not groups:
        raise ValueError("No finite values to plot in ridge mode.")
    groups.sort(key=lambda group: (period_starts[group[1]], list(data).index(group[0])))
    all_values = [v for _, _, samples in groups for v in samples]
    scale = max(max(all_values) - min(all_values), abs(all_values[0]) * 0.01, 1e-6)
    bandwidths = [
        max(float(np.std(samples)) * len(samples) ** (-0.2), scale * 0.01)
        for _, _, samples in groups
    ]
    grid = np.linspace(
        min(all_values) - 3 * max(bandwidths),
        max(all_values) + 3 * max(bandwidths),
        256,
    )
    rows: list[str] = []
    curves = []
    for (name, period, samples), bandwidth in zip(groups, bandwidths, strict=True):
        label = f"{name} ({period}; n={len(samples)})"
        row_label = label if layout == "stacked" else period
        if row_label not in rows:
            rows.append(row_label)
        density = np.zeros(len(grid))
        for sample in samples:
            density += np.exp(-0.5 * ((grid - sample) / bandwidth) ** 2)
        density /= density.max()
        curves.append((label, rows.index(row_label), grid.tolist(), density.tolist()))
    return curves, rows


class RidgeCurve(NamedTuple):
    label: str
    row: int
    x: list[float]
    y: list[float]
    density: list[float]


def prepare_ridge(
    data: dict[str, TimeSeries],
    cycle: str | None,
    values: str,
    layout: str,
    tz: tzinfo | None,
    unit: str,
) -> tuple[list[RidgeCurve], list[str], str]:
    """Position peak-normalized densities above their row baselines."""
    curves, rows = densities(data, cycle or "year", values, layout, tz)
    xlabel = {"returns": "Return (%)", "delta": f"Change ({unit})"}.get(values, unit)
    positioned = [
        RidgeCurve(label, row, x, [row + 1.2 * d for d in density], density)
        for label, row, x, density in curves
    ]
    return positioned, rows, xlabel
