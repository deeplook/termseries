"""Ridge preparation and renderer regression checks."""

import math
from datetime import datetime, timezone

import pytest

from termseries.ridge import densities


def sample():
    return {
        name: [
            (datetime(year, 1, day, tzinfo=timezone.utc), value)
            for year in (2023, 2024)
            for day, value in ((1, 10.0), (2, 20.0))
        ]
        for name in ("A", "B")
    }


@pytest.mark.parametrize("layout,count", [("stacked", 4), ("overlay", 2)])
def test_layout(layout, count):
    curves, rows = densities(sample(), "year", "raw", layout, timezone.utc)
    assert len(rows) == count
    assert len(curves) == 4
    assert all(max(y) == 1 for _, _, _, y in curves)


@pytest.mark.parametrize("values", ["raw", "returns", "delta"])
def test_finite_density(values):
    curves, _ = densities(sample(), "year", values, "stacked", timezone.utc)
    assert all(math.isfinite(v) for _, _, x, y in curves for v in x + y)


def test_constant_and_missing():
    data = {
        "A": [
            (datetime(2024, 1, d, tzinfo=timezone.utc), v)
            for d, v in enumerate([2.0, 2.0, math.nan, 2.0], 1)
        ]
    }
    curves, _ = densities(data, "year", "raw", "stacked", timezone.utc)
    assert max(curves[0][3]) == 1
    with pytest.raises(ValueError, match="No finite"):
        densities({"A": []}, "year", "raw", "stacked", timezone.utc)


def test_renderers():
    from termseries.browser import build_figure
    from termseries.render import _render_png

    assert _render_png(sample(), (4, 2), "2y", mode="ridge").startswith(b"\x89PNG")
    pytest.importorskip("plotly")
    fig = build_figure(sample(), (4, 2), "2y", mode="ridge", ridge_layout="overlay")
    assert fig.layout.xaxis.type != "date"
    assert len(fig.layout.yaxis.tickvals) == 2
