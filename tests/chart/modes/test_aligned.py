"""Event alignment and renderer behavior."""

import math
from datetime import datetime, timedelta, timezone

import pytest
from typer.testing import CliRunner

from termseries.chart.modes.aligned import align_series
from termseries.cli import app

START = datetime(2024, 1, 1, tzinfo=timezone.utc)
DATA = {
    "A": [(START, 10.0), (START + timedelta(days=1), 20.0)],
    "B": [(START + timedelta(days=3), 40.0), (START + timedelta(days=4), 60.0)],
}


def test_automatic():
    result = align_series(DATA)
    assert result["A"] == ([0.0, 1.0], [100.0, 200.0])
    assert result["B"] == ([0.0, 1.0], [100.0, 150.0])


def test_explicit_and_negative():
    result = align_series({"A": DATA["A"]}, {"A": START + timedelta(hours=12)})
    assert result["A"] == ([-0.5, 0.5], [50.0, 100.0])
    assert align_series(DATA, values="raw")["A"][1] == [10.0, 20.0]


def test_missing_and_zero():
    points = {"A": [(START, math.nan), (START + timedelta(days=1), 2.0)]}
    assert align_series(points)["A"][0] == [-1.0, 0.0]
    with pytest.raises(ValueError, match="baseline"):
        align_series({"A": [(START, 0.0)]})
    with pytest.raises(ValueError, match="exactly every"):
        align_series(DATA, {"A": START})


def test_renderers():
    from termseries.browser import build_figure
    from termseries.render import _render_png

    assert _render_png(DATA, (4, 2), "4d", mode="aligned").startswith(b"\x89PNG")
    pytest.importorskip("plotly")
    figure = build_figure(DATA, (4, 2), "4d", mode="aligned")
    assert list(figure.data[1].x) == [0.0, 24.0]
    assert figure.layout.xaxis.type == "linear"


@pytest.mark.parametrize(
    "args",
    [
        ["--align", "bad"],
        ["--aligned-values", "bad"],
        ["--mode", "aligned", "--align", "bad"],
    ],
)
def test_invalid_cli(args):
    assert CliRunner().invoke(app, [*args, "yahoo", "A"]).exit_code != 0


def test_cli_passes_explicit_events(monkeypatch):
    from unittest.mock import Mock

    import termseries.cli as cli

    render = Mock(return_value=b"png")
    monkeypatch.setattr(cli, "fetch_yahoo_series", lambda *args, **kwargs: DATA)
    monkeypatch.setattr(cli, "_render_png", render)
    monkeypatch.setattr(cli, "_output_png", Mock())
    result = CliRunner().invoke(
        app,
        [
            "--mode",
            "aligned",
            "--align",
            "A=2024-01-01",
            "--align",
            "B=2024-01-04",
            "yahoo",
            "A",
            "B",
        ],
    )
    assert result.exit_code == 0, result.output
    assert render.call_args.kwargs["align"]["A"] == START
    assert render.call_args.kwargs["aligned_values"] == "indexed"


@pytest.mark.parametrize(
    "span,label",
    [
        (0, "Seconds"),
        (60 / 86400, "Seconds"),
        (120 / 86400, "Minutes"),
        (2 / 24, "Hours"),
        (2, "Days"),
        (14, "Weeks"),
        (60, "Months"),
        (2 * 365.2425, "Years"),
    ],
)
def test_elapsed_units(span, label):
    from termseries.chart.modes.aligned import elapsed_unit

    unit, divisor = elapsed_unit({"A": ([0.0, span], [1.0, 2.0])})
    assert unit == label
    assert divisor > 0
    assert elapsed_unit({"A": ([-span, 0.0], [1.0, 2.0])}) == (unit, divisor)


def test_unit_uses_combined_series_range():
    from termseries.chart.modes.aligned import elapsed_unit

    assert elapsed_unit({"A": ([-8.0], [1.0]), "B": ([8.0], [2.0])}) == ("Weeks", 7)


def test_baseline_timestamp_exposed():
    from termseries.browser import build_figure
    from termseries.chart.modes.aligned import alignment_labels

    event = START + timedelta(hours=12)
    subset = {"A": DATA["A"]}
    labels = alignment_labels(subset, {"A": event}, "indexed")
    assert event.isoformat() in labels["A"]
    assert (START + timedelta(days=1)).isoformat() in labels["A"]
    assert "baseline" not in alignment_labels(subset, None, "raw")["A"]
    pytest.importorskip("plotly")
    fig = build_figure(subset, (4, 2), "2d", mode="aligned", align={"A": event})
    assert fig.data[0].meta == labels["A"]
    assert "%{meta}" in fig.data[0].hovertemplate
    assert fig.layout.yaxis.title.text == "Index (baseline = 100)"


def test_aligned_png_legend_uses_only_series_names():
    from unittest.mock import patch

    from termseries.render import _render_png

    labels = []

    def capture_legend(ax):
        labels.extend(ax.get_legend_handles_labels()[1])

    with patch(
        "matplotlib.axes.Axes.legend", autospec=True, side_effect=capture_legend
    ):
        _render_png(DATA, (4, 1), "7d", mode="aligned")
    assert labels == ["A", "B"]
