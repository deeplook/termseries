"""Legend placement, label shortening and space allocation."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from matplotlib.axes import Axes
from matplotlib.figure import Figure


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
