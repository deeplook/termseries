"""Ridge preparation and renderer regression checks."""

import math
from datetime import datetime, timezone

import pytest

from termseries.chart.modes.ridge import densities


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


def test_overlay_chronology_and_counts():
    data = {
        "late": [(datetime(2025, 1, 1, tzinfo=timezone.utc), 3.0)],
        "early": [
            (datetime(2023, 1, 1, tzinfo=timezone.utc), 1.0),
            (datetime(2024, 1, 1, tzinfo=timezone.utc), 2.0),
            (datetime(2024, 1, 2, tzinfo=timezone.utc), math.nan),
        ],
    }
    curves, rows = densities(data, "year", "raw", "overlay", timezone.utc)
    assert rows == ["2023", "2024", "2025"]
    assert all("n=1" in label for label, _, _, _ in curves)


def test_series_colors_stable_across_periods():
    pytest.importorskip("plotly")
    from termseries.browser import build_figure

    fig = build_figure(sample(), (4, 2), "2y", mode="ridge", ridge_layout="overlay")
    colors = {}
    for trace in fig.data:
        if not trace.name:
            continue
        name = trace.name.split(" (")[0]
        assert "n=2" in trace.name
        if name in colors:
            assert colors[name] == trace.line.color
        colors[name] = trace.line.color
    assert colors["A"] != colors["B"]


def test_duration_cycles_share_origin_across_series():
    from datetime import timedelta

    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    data = {
        "early": [(start, 1.0), (start + timedelta(days=10), 2.0)],
        "late": [(start + timedelta(days=10), 3.0)],
    }
    curves, rows = densities(data, "10d", "raw", "overlay", timezone.utc)
    assert rows == ["chunk 1", "chunk 2"]
    late = next(curve for curve in curves if curve[0].startswith("late ("))
    early_second = next(
        curve for curve in curves if curve[0].startswith("early (chunk 2")
    )
    assert late[1] == early_second[1] == 1
    assert "chunk 2" in late[0]


def test_duration_origin_independent_of_input_order():
    from datetime import timedelta

    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    data = {
        "late": [(start + timedelta(days=20), 3.0)],
        "early": [(start + timedelta(days=10), 2.0), (start, 1.0)],
    }
    curves, rows = densities(data, "10d", "raw", "overlay", timezone.utc)
    assert rows == ["chunk 1", "chunk 2", "chunk 3"]
    assert any(label.startswith("late (chunk 3") for label, _, _, _ in curves)
