"""Legend placement, label shortening and space allocation."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.legend import Legend

from termseries.chart.legends import (
    CORNERS,
    INSET,
    choose_spots,
    corner,
    explicit_spot,
    overlaps,
    spots,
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


def place_legend(
    fig: Figure,
    ax: Axes,
    legend_placement: str,
    legend_cols: int,
    legend_rows: int,
    handles: list[Any] | None = None,
) -> Any:
    """Place the legend of *ax*; *handles* also lists lines of twin axes."""
    extra: dict[str, Any] = {"handles": handles} if handles else {}
    if legend_placement == "outside":
        legend = ax.legend(
            **extra,
            ncols=legend_cols,
            loc="upper center",
            bbox_to_anchor=(0.5, -0.32),
            frameon=True,
        )
        fig.subplots_adjust(bottom=min(0.52, 0.16 + 0.08 * legend_rows))
    elif legend_placement == "inside-top-left":
        legend = ax.legend(
            **extra,
            ncols=legend_cols,
            loc="upper left",
            bbox_to_anchor=(0.02, 0.98),
            frameon=True,
            borderaxespad=0.0,
        )
    elif legend_placement in CORNERS:
        vertical, horizontal = legend_placement.split("-")
        legend = ax.legend(
            **extra,
            ncols=legend_cols,
            loc=f"{vertical} {horizontal}",
            bbox_to_anchor=(
                INSET if horizontal == "left" else 1 - INSET,
                {"upper": 1 - INSET, "center": 0.5, "lower": INSET}[vertical],
            ),
            frameon=True,
            borderaxespad=0.0,
        )
    elif legend_placement == "inside-left":
        legend = ax.legend(
            **extra,
            ncols=legend_cols,
            loc="center left",
            bbox_to_anchor=(0.02, 0.5),
            frameon=True,
            borderaxespad=0.0,
        )
    else:
        legend = ax.legend(
            **extra,
            ncols=legend_cols,
            loc="best",
            frameon=True,
        )
    return legend


def _axis_legend(
    ax: Axes,
    handles: list[Any],
    title: str,
    side: str,
    corner: tuple[float, float] = (0.0, 0.0),
    ncols: int = 1,
) -> Legend:
    """Add a legend with its lower left or right corner at *corner* (axes fractions)."""
    legend = Legend(
        ax,
        handles,
        [handle.get_label() for handle in handles],
        title=title,
        loc=f"lower {side}",
        bbox_to_anchor=corner,
        ncols=ncols,
        frameon=True,
        borderaxespad=0.0,
    )
    ax.add_artist(legend)
    return legend


def place_axis_legends(
    fig: Figure,
    ax: Axes,
    groups: Sequence[tuple[list[Any], str]],
    below: bool,
    grow: bool = True,
    locations: Sequence[str] = ("auto", "auto"),
) -> list[Legend] | None:
    """Draw one legend per y-axis, the first at the left and the second at the right.

    *groups* holds ``(handles, title)`` for each axis; *ax* must be the topmost
    axes so that no line covers a legend. Each legend goes where it covers the
    fewest data points on its own side of the plot. If every spot covers more
    than a few, nothing is drawn and ``None`` is returned, so that the caller
    can make room and ask again with ``below=True``.

    *locations* holds the choice for each legend: ``auto`` or a corner (see
    :func:`termseries.chart.legends.corner`). A corner is used as it is; the
    other legend then avoids it, and stays inside even if it covers some data.

    Below the plot the legends sit side by side, each laid out in as few rows as
    let both fit across the plot's width (one row if they can). The figure gets
    taller to make room if *grow* is set; otherwise the plot shrinks.
    """
    sides = ("left", "right")
    if below:
        return _legends_below(fig, ax, groups, grow)

    fig.canvas.draw()  # settles the axes position and text sizes
    renderer = fig.canvas.get_renderer()  # type: ignore[attr-defined]
    to_axes = ax.transAxes.inverted()
    lines = []
    for line in {handle for handles, _ in groups for handle in handles}:
        pixels = line.get_transform().transform(line.get_xydata())
        lines.append(to_axes.transform(pixels))
    candidates = []
    anchors = []
    for side, (handles, title), location in zip(sides, groups, locations, strict=True):
        probe = _axis_legend(ax, handles, title, side)
        box = to_axes.transform_bbox(probe.get_window_extent(renderer))
        probe.remove()
        name = corner(location, side)
        if name is None:
            candidates.append(spots(side, box.width, box.height))
            anchors.append(side)
        else:
            candidates.append([explicit_spot(name, box.width, box.height)])
            anchors.append(name.split("-")[1])
    taken = [
        spot[0]
        for spot, location in zip(candidates, locations, strict=True)
        if location != "auto"
    ]
    candidates = [
        spot
        if location != "auto"
        else [rect for rect in spot if not any(overlaps(rect, t) for t in taken)]
        or spot
        for spot, location in zip(candidates, locations, strict=True)
    ]
    choice = choose_spots(lines, candidates, forced=bool(taken))
    if choice is None:
        return None
    legends = []
    for anchor, (handles, title), spot, index in zip(
        anchors, groups, candidates, choice, strict=True
    ):
        x0, y0, x1, _ = spot[index]
        legends.append(
            _axis_legend(
                ax, handles, title, anchor, (x0 if anchor == "left" else x1, y0)
            )
        )
    return legends


def _legends_below(
    fig: Figure, ax: Axes, groups: Sequence[tuple[list[Any], str]], grow: bool
) -> list[Legend]:
    """Put both legends under the x-axis, anchored to the figure's bottom edge."""
    sides = ("left", "right")
    fig.canvas.draw()  # text sizes and the plot's width
    renderer = fig.canvas.get_renderer()  # type: ignore[attr-defined]
    box = ax.get_window_extent(renderer)
    # Ticks and axis label: only the primary axes draw an x-axis, not its twin.
    x_axes = [a.xaxis.get_tightbbox(renderer) for a in fig.axes]
    labels = box.y0 - min(b.y0 for b in x_axes if b is not None)
    most = max(len(handles) for handles, _ in groups)
    for rows in range(1, most + 1):
        legends = [
            _axis_legend(ax, handles, title, side, ncols=math.ceil(len(handles) / rows))
            for side, (handles, title) in zip(sides, groups, strict=True)
        ]
        used = sum(legend.get_window_extent(renderer).width for legend in legends)
        if used + 0.03 * box.width <= box.width or rows == most:
            break
        for legend in legends:
            legend.remove()
    height = max(legend.get_window_extent(renderer).height for legend in legends)
    pad = 0.1 * fig.dpi
    width_px, old_px = fig.get_size_inches() * fig.dpi
    new_px = old_px + (height + 2 * pad if grow else 0)
    top_px = old_px * (1 - fig.subplotpars.top)
    if grow:
        fig.set_size_inches(width_px / fig.dpi, new_px / fig.dpi)
    # Room under the plot: axis labels, a gap, the legends and a bottom margin.
    fig.subplots_adjust(
        bottom=min(0.6, (labels + 3 * pad + height) / new_px), top=1 - top_px / new_px
    )
    left, right = ax.get_position().x0, ax.get_position().x1
    for legend, x in zip(legends, (left, right), strict=True):
        legend.set_bbox_to_anchor((x, pad / new_px), transform=fig.transFigure)
    return legends
