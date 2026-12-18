"""Plotly values, axes, time zones and drawing styles."""

from __future__ import annotations

import math
from datetime import timedelta, timezone
from unittest.mock import patch

import pytest

from termseries.browser import build_figure
from termseries.browser.figure import RIGHT_AXIS_MARGIN
from termseries.timeseries.gaps import apply_gaps
from termseries.timeseries.trading import TradingClock
from tests.browser.support import DATA, START


def test_trading_html_uses_numeric_axis_tick_installer() -> None:
    pytest.importorskip("plotly")
    from datetime import datetime, timezone

    from termseries.browser.html import render_html
    from termseries.timeseries.trading import TradingClock

    utc = timezone.utc
    a = datetime(2026, 11, 25, 16, tzinfo=utc)
    b = datetime(2026, 11, 27, 16, tzinfo=utc)
    clock = TradingClock(
        [
            (a.replace(hour=9), a.replace(day=26, hour=1)),
            (b.replace(hour=9), b.replace(day=28, hour=1)),
        ],
        a,
        b,
    )
    html = render_html(
        {"AAPL": [(a, 100.0), (b, 101.0)]},
        (4, 1),
        "2d",
        time_axis="trading",
        trading_clock=clock,
    )
    assert '"trading":true' in html
    assert '"origin_offset":' in html
    assert "if (meta.trading)" in html
    assert "numericTradingTicks" in html


@pytest.mark.parametrize("gaps,missing", [("connect", 0), ("show", 1), ("7h", 0)])
def test_gap_policy(gaps: str, missing: int) -> None:
    pytest.importorskip("plotly")
    fig = build_figure(apply_gaps(DATA, gaps), (4, 1), "1d")
    assert list(fig.data[0].y).count(None) == missing
    assert fig.data[0].connectgaps is False


def test_trading_axis_has_shared_numeric_coordinates_and_real_hover() -> None:
    pytest.importorskip("plotly")
    from datetime import datetime, timezone

    def t(s: str) -> datetime:
        return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)

    clock = TradingClock(
        [
            (t("2026-11-25T09:00"), t("2026-11-26T01:00")),
            (t("2026-11-27T09:00"), t("2026-11-28T01:00")),
        ],
        t("2026-11-25T10:00"),
        t("2026-11-27T12:00"),
    )
    series = {
        "A": [(t("2026-11-25T10:00"), 1.0), (t("2026-11-27T10:00"), 2.0)],
        "B": [(t("2026-11-25T10:00"), 3.0)],
    }
    figure = build_figure(
        series,
        (4, 1),
        "5d",
        time_axis="trading",
        trading_clock=clock,
        tz="America/New_York",
    )
    assert figure.layout.xaxis.type == "linear"
    assert figure.data[0].x[0] == figure.data[1].x[0] == 0
    assert figure.data[0].x[1] == clock.position(t("2026-11-27T10:00"))
    assert len(figure.data[1].x) == 1
    assert "Nov 27" in " ".join(figure.layout.xaxis.ticktext)
    assert "2026-11-27 05:00:00" in figure.data[0].customdata[1]


@pytest.mark.parametrize(
    "mode", ["absolute", "indexed", "returns", "drawdown", "delta", "cumulative", "log"]
)
def test_modes(mode: str) -> None:
    pytest.importorskip("plotly")
    fig = build_figure(DATA, (4, 1), "1d", mode=mode)
    assert len(fig.data[0].y) == (3 if mode in ("returns", "delta") else 4)
    assert fig.layout.yaxis.type == ("log" if mode == "log" else "linear")


def test_missing_math_values_do_not_connect() -> None:
    pytest.importorskip("plotly")
    data = {
        "A": [
            (START, 1),
            (START + timedelta(hours=1), math.nan),
            (START + timedelta(hours=2), 3),
        ]
    }
    fig = build_figure(data, (4, 1), "1d")
    assert list(fig.data[0].y) == [1, None, 3]


def test_relative_date_join() -> None:
    pytest.importorskip("plotly")
    fig = build_figure(
        {"A": DATA["Sensor"], "B": DATA["Sensor"]}, (4, 1), "1d", mode="relative"
    )
    assert list(fig.data[0].y) == [1]


def test_utc_geometry_and_requested_bounds() -> None:
    pytest.importorskip("plotly")
    end = START + timedelta(hours=8)
    fig = build_figure(DATA, (4, 1), "1d", tz="Europe/Berlin", xlim=(START, end))
    # Numeric dates are interpreted in the browser timezone by Plotly.js.
    # UTC strings keep geometry independent of the viewing machine's timezone.
    assert fig.data[0].x[0] == "2026-10-25T00:00:00"
    assert tuple(fig.layout.xaxis.range) == (
        "2026-10-25T00:00:00",
        "2026-10-25T08:00:00",
    )
    assert "CEST +0200" in fig.data[0].customdata[0]
    assert "CET +0100" in fig.data[0].customdata[1]


def test_local_zone_is_saved() -> None:
    pytest.importorskip("plotly")
    pytest.importorskip("tzlocal")
    with patch("tzlocal.get_localzone_name", return_value="Asia/Kolkata"):
        fig = build_figure(DATA, (4, 1), "1d", tz="local")
    assert fig.layout.meta["timezone"] == "Asia/Kolkata"
    assert "+0530" in fig.data[0].customdata[0]


def test_seasonal_axis_metadata() -> None:
    pytest.importorskip("plotly")
    from termseries.chart.modes.seasonal import wrap_series

    data = wrap_series(DATA, "7d", tz=timezone.utc)
    fig = build_figure(data, (4, 1), "1d", mode="seasonal", cycle="7d", cycle_count=1)
    assert fig.layout.meta["weekly"] is True
    assert "2000" not in fig.data[0].customdata[0]


@pytest.mark.parametrize(
    "style,shape",
    [
        ("linear", "linear"),
        ("step-pre", "vh"),
        ("step-post", "hv"),
        ("step-mid", "hvh"),
    ],
)
def test_step_shapes(style: str, shape: str) -> None:
    pytest.importorskip("plotly")
    fig = build_figure(apply_gaps(DATA, "show"), (4, 1), "1d", line_style=style)
    assert fig.data[0].line.shape == shape
    assert fig.data[0].y[-2] is None


@pytest.mark.parametrize(
    "width,start,end,zone,minimum",
    [
        (450, "2026-01-01", "2026-04-30", "UTC", 4),
        (230, "2026-01-01", "2026-04-30", "UTC", 4),
        (450, "2026-10-25 00:00", "2026-10-25 02:00", "Europe/Berlin", 4),
    ],
)
def test_adaptive_time_labels(
    width: int, start: str, end: str, zone: str, minimum: int
) -> None:
    """Execute the real tick script: compact, horizontal, responsive, DST-safe."""
    import json
    import shutil
    import subprocess

    from termseries.browser import _TICKS

    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is needed to execute the browser tick formatter")
    fixture = {
        "layout": {"meta": {"timezone": zone}, "xaxis": {"title": {"text": "Time"}}},
        "_fullLayout": {"xaxis": {"range": [start, end], "_length": width}},
    }
    harness = (
        "const fixture = " + json.dumps(fixture) + ";\n"
        "fixture.on = () => {};\n"
        "global.document = {getElementById: () => fixture};\n"
        "global.ResizeObserver = class {observe() {}};\n"
        "global.Plotly = {relayout: (_, update) => {\n"
        " console.log(JSON.stringify(update)); return Promise.resolve(); }};\n"
    )
    result = subprocess.run(
        [node, "-e", harness + _TICKS], capture_output=True, text=True, check=True
    )
    update = json.loads(result.stdout)
    labels = update["xaxis.ticktext"]
    assert update["xaxis.tickangle"] == 0
    assert len(labels) >= minimum
    assert all(len(label.split("<br>")[0]) <= 8 for label in labels)
    if zone == "Europe/Berlin":
        assert any("GMT+2" in label for label in labels)
        assert any("GMT+1" in label for label in labels)
    else:
        assert all("2026" not in label and "GMT" not in label for label in labels)


def test_right_axis_traces_and_layout() -> None:
    pytest.importorskip("plotly")
    data = {"price": DATA["Sensor"], "volume": DATA["Sensor"]}
    fig = build_figure(
        data, (4, 1), "1d", value_unit="USD", right=("volume",), right_unit="shares"
    )
    assert [(trace.name, trace.yaxis) for trace in fig.data] == [
        ("price", "y"),
        ("volume", "y2"),
    ]
    assert [trace.legend for trace in fig.data] == ["legend", "legend2"]
    assert fig.layout.yaxis.title.text == "Close (USD)"
    assert fig.layout.yaxis2.title.text == "shares"
    assert fig.layout.yaxis2.overlaying == "y"
    assert fig.layout.yaxis2.side == "right"
    assert fig.layout.yaxis2.showgrid is False
    assert fig.layout.margin.r == RIGHT_AXIS_MARGIN
    # one legend per axis, titled with its unit, inside the plot's upper corners
    assert fig.layout.legend.title.text == "Close (USD)"
    assert fig.layout.legend2.title.text == "shares"
    assert (fig.layout.legend.xanchor, fig.layout.legend2.xanchor) == ("left", "right")
    assert fig.layout.legend.x < 0.5 < fig.layout.legend2.x
    assert fig.layout.legend.orientation is None
    # a thin frame, as in the PNG; only inside the plot
    for legend in (fig.layout.legend, fig.layout.legend2):
        assert legend.borderwidth == 1 and legend.bordercolor
    assert fig.layout.margin.t == 65
    assert fig.data[0].line.color != fig.data[1].line.color


def test_axis_legends_go_where_they_cover_no_data() -> None:
    pytest.importorskip("plotly")
    hours = [START + timedelta(hours=h) for h in range(10)]
    falling = [(t, float(10 - i)) for i, t in enumerate(hours)]
    rising = [(t, float(i)) for i, t in enumerate(hours)]
    fig = build_figure(
        {"a": falling, "b": rising}, (4, 1), "1d", right=("b",), value_unit="USD"
    )
    # Each line fills the top corner on its own side, so neither legend sits there.
    assert fig.layout.legend.y < 0.98
    assert fig.layout.legend2.y < 0.98
    assert fig.layout.legend.orientation is None


def test_long_axis_legends_run_above_the_plot() -> None:
    pytest.importorskip("plotly")
    zigzag = [(START + timedelta(hours=h), float(h % 2 * 9)) for h in range(20)]
    data = {f"sensor.room_{i}": zigzag for i in range(5)}
    fig = build_figure(data, (4, 1), "1d", right=("sensor.room_4",))
    assert [trace.name for trace in fig.data] == [f"room_{i}" for i in range(5)]
    assert fig.layout.legend.orientation == fig.layout.legend2.orientation == "h"
    assert fig.layout.legend.y == fig.layout.legend2.y > 1
    assert fig.layout.margin.t > 65
    # the shared prefix moves to the title; hover keeps the full name
    assert fig.layout.title.text.endswith("sensor.*")
    assert "sensor.room_0" in fig.data[0].hovertemplate


def test_right_axis_follows_log_scale() -> None:
    pytest.importorskip("plotly")
    data = {"a": DATA["Sensor"], "b": DATA["Sensor"]}
    fig = build_figure(data, (4, 1), "1d", mode="log", right=("b",))
    assert (fig.layout.yaxis.type, fig.layout.yaxis2.type) == ("log", "log")


def test_without_right_axis_there_is_no_second_axis() -> None:
    pytest.importorskip("plotly")
    fig = build_figure(DATA, (4, 1), "1d")
    assert "yaxis2" not in fig.to_plotly_json()["layout"]
    assert fig.data[0].yaxis == "y"
    assert fig.layout.margin.r == 25
    assert fig.layout.legend.xref is None  # the default legend is fine with one axis


def test_right_axis_rejects_unit_free_modes() -> None:
    pytest.importorskip("plotly")
    data = {"a": DATA["Sensor"], "b": DATA["Sensor"]}
    with pytest.raises(ValueError, match="requires mode absolute"):
        build_figure(data, (4, 1), "1d", mode="indexed", right=("b",))


def test_dense_trace_marks_only_points_isolated_by_gaps() -> None:
    from datetime import timedelta

    pytest.importorskip("plotly")
    values = [1.0] * 120
    values[50] = values[52] = float("nan")
    series = {"A": [(START + timedelta(minutes=i), v) for i, v in enumerate(values)]}
    trace = build_figure(series, (4, 1), "1d").data[0]
    assert trace.mode == "lines+markers"
    assert [i for i, size in enumerate(trace.marker.size) if size] == [51]

    unbroken = {"A": [(stamp, 1.0) for stamp, _ in series["A"]]}
    assert build_figure(unbroken, (4, 1), "1d").data[0].mode == "lines"


def test_legends_above_the_plot_have_no_frame() -> None:
    pytest.importorskip("plotly")
    names = ["a" * 40 + str(i) for i in range(12)]
    data = dict.fromkeys(names, DATA["Sensor"])
    fig = build_figure(data, (4, 1), "1d", right=tuple(names[6:]), value_unit="USD")
    assert fig.layout.legend.orientation == "h"
    assert not fig.layout.legend.borderwidth


def test_legend_locations_in_both_backends_layouts() -> None:
    pytest.importorskip("plotly")
    data = {"price": DATA["Sensor"], "volume": DATA["Sensor"]}
    fig = build_figure(
        data,
        (4, 1),
        "1d",
        right=("volume",),
        legend_loc="lower-right",
        right_legend_loc="upper-left",
    )
    first, second = fig.layout.legend, fig.layout.legend2
    assert (first.xanchor, first.x) == ("right", pytest.approx(0.98))
    assert first.y < 0.2
    assert (second.xanchor, second.x) == ("left", pytest.approx(0.02))
    assert second.y > 0.5
    assert first.borderwidth == 1 and second.borderwidth == 1


def test_a_fixed_legend_pushes_the_automatic_one_away_in_plotly() -> None:
    pytest.importorskip("plotly")
    data = {"price": DATA["Sensor"], "volume": DATA["Sensor"]}
    fig = build_figure(data, (4, 1), "1d", right=("volume",), legend_loc="upper-right")
    assert fig.layout.legend.xanchor == "right"
    assert fig.layout.legend2.xanchor == "right"
    assert fig.layout.legend2.y < fig.layout.legend.y


def test_below_puts_both_legends_under_the_plot() -> None:
    pytest.importorskip("plotly")
    data = {"price": DATA["Sensor"], "volume": DATA["Sensor"]}
    fig = build_figure(data, (4, 1), "1d", right=("volume",), right_legend_loc="below")
    for legend in (fig.layout.legend, fig.layout.legend2):
        assert legend.orientation == "h" and legend.y < 0
    assert fig.layout.margin.b > 65


@pytest.mark.parametrize(
    "location,expected",
    [
        ("upper-left", ("left", "top")),
        ("lower-right", ("right", "bottom")),
        ("center-right", ("right", "middle")),
        ("top", ("left", "top")),
    ],
)
def test_the_only_legend_goes_where_asked(
    location: str, expected: tuple[str, str]
) -> None:
    pytest.importorskip("plotly")
    fig = build_figure(DATA, (4, 1), "1d", legend_loc=location)
    assert (fig.layout.legend.xanchor, fig.layout.legend.yanchor) == expected
    assert fig.layout.legend.borderwidth == 1


def test_below_the_only_legend() -> None:
    pytest.importorskip("plotly")
    fig = build_figure(DATA, (4, 1), "1d", legend_loc="below")
    assert fig.layout.legend.orientation == "h" and fig.layout.legend.y < 0
    assert fig.layout.margin.b > 65


def test_auto_legend_is_left_to_plotly() -> None:
    pytest.importorskip("plotly")
    fig = build_figure(DATA, (4, 1), "1d")
    assert fig.layout.legend.x is None and fig.layout.legend.y is None
