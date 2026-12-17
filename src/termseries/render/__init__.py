"""Matplotlib PNG rendering."""

from __future__ import annotations

import matplotlib

matplotlib.use(
    "Agg"
)  # headless: never touch a GUI toolkit (e.g. missing Tk on Windows)

from termseries.chart.transforms import _transform_cumulative as _transform_cumulative
from termseries.chart.transforms import _transform_delta as _transform_delta
from termseries.chart.transforms import _transform_drawdown as _transform_drawdown
from termseries.chart.transforms import _transform_indexed as _transform_indexed
from termseries.chart.transforms import _transform_returns as _transform_returns
from termseries.render.axes import (
    _calendar_divider_locator as _calendar_divider_locator,
)
from termseries.render.axes import (
    _xtick_labels_fit_horizontally as _xtick_labels_fit_horizontally,
)
from termseries.render.figure import _render_png as _render_png
from termseries.render.legend import _display_series_name as _display_series_name
from termseries.render.legend import _legend_layout as _legend_layout


def _register_style_aliases() -> None:
    """Keep ``plt.style.use("termseries.dark")`` and ``"termseries.light"`` working.

    The style files live in :mod:`termseries.render.styles`, so Matplotlib's own
    ``package.name`` lookup would now need the long name.
    """
    from importlib.resources import as_file, files

    from matplotlib import rc_params_from_file
    from matplotlib.style import library

    for theme in ("dark", "light"):
        with as_file(files("termseries.render.styles") / f"{theme}.mplstyle") as path:
            library[f"termseries.{theme}"] = rc_params_from_file(
                path, use_default_template=False
            )


_register_style_aliases()
