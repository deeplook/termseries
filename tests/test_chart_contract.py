"""Compare renderer inputs before rasterization and HTML serialization."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from matplotlib.axes import Axes

from termseries.browser import build_figure
from termseries.render import _render_png

START = datetime(2026, 1, 1, 23, tzinfo=timezone.utc)


@pytest.mark.parametrize("backend", ["png", "plotly"])
@pytest.mark.parametrize(
    ("mode", "values", "expected"),
    [
        ("relative", [2, 0, 4], [4, None, 2]),
        ("indexed", [2, 4, 6], [100, 200, 300]),
        ("log", [2, -1, 4], [2, None, 4]),
        ("returns", [2, 0, 4], [-100, None]),
        ("delta", [2, 0, 4], [-2, 4]),
        ("absolute", [2, float("nan"), 4], [2, None, 4]),
    ],
)
def test_plotted_values(
    backend: str, mode: str, values: list[float], expected: list[float | None]
) -> None:
    import math

    times = [START + timedelta(days=i) for i in range(3)]
    data = {"B": list(zip(times, values, strict=True))}
    if mode == "relative":
        data = {"A": [(dt + timedelta(hours=2), 8.0) for dt in times], **data}
    if backend == "png":
        original = Axes.plot
        with patch.object(Axes, "plot", autospec=True, side_effect=original) as plot:
            _render_png(data, (4, 1), "7d", mode=mode, tz="Europe/Berlin")
        actual = [None if math.isnan(v) else v for v in plot.call_args.args[2]]
    else:
        pytest.importorskip("plotly")
        fig = build_figure(data, (4, 1), "7d", mode=mode, tz="Europe/Berlin")
        actual = list(fig.data[0].y)
    assert actual == expected


@pytest.mark.parametrize("mode", ["returns", "delta"])
@pytest.mark.parametrize("backend", ["png", "plotly"])
def test_singleton_changes(mode: str, backend: str) -> None:
    if backend == "plotly":
        pytest.importorskip("plotly")
    render = build_figure if backend == "plotly" else _render_png
    data = {"short": [(START, 100.0)]}
    with pytest.raises(ValueError, match="at least two observations"):
        render(data, (4, 1), "7d", mode=mode)
    data["long"] = [(START, 10.0), (START + timedelta(days=1), 20.0)]
    render(data, (4, 1), "7d", mode=mode)


def test_relative_local_day_uses_last_value() -> None:
    from termseries.chart.transforms import prepare_series

    noon = datetime(2026, 1, 5, 12).astimezone()
    later = noon + timedelta(hours=1)
    result = prepare_series(
        {"A": [(noon, 1.0), (later, 6.0)], "B": [(noon, 2.0)]}, "relative", None
    )
    assert result == {"A/B": [(noon.replace(hour=0), 3.0)]}


@pytest.mark.parametrize("backend", ["png", "plotly"])
@pytest.mark.parametrize(
    ("mode", "values", "error"),
    [
        ("absolute", [], "No data"),
        ("absolute", [float("nan")], "No finite"),
        ("indexed", [0.0, 2.0], "nonzero"),
        ("relative", [0.0, 0.0], "denominator"),
        ("log", [-2.0, 0.0], "positive"),
    ],
)
def test_undefined_chart(
    backend: str, mode: str, values: list[float], error: str
) -> None:
    if backend == "plotly":
        pytest.importorskip("plotly")
    render = build_figure if backend == "plotly" else _render_png
    data = {"B": [(START + timedelta(days=i), v) for i, v in enumerate(values)]}
    if mode == "relative":
        data = {"A": [(START, 2.0)], **data}
    with pytest.raises(ValueError, match=error):
        render(data, (4, 1), "7d", mode=mode)


@pytest.mark.parametrize(
    ("mode", "label"),
    [
        ("returns", "Hourly change (%)"),
        ("delta", "Hourly change (kW)"),
        ("indexed", "% of start"),
        ("log", "kW (log)"),
        ("absolute", "kW"),
        ("seasonal", "kW"),
        ("drawdown", "% from peak"),
        ("cumulative", "Cumulative (kW)"),
    ],
)
def test_axes_match(mode: str, label: str) -> None:
    pytest.importorskip("plotly")
    data = {"A": [(START, 2.0), (START + timedelta(hours=1), 3.0)]}
    with (
        patch.object(
            Axes, "set_ylabel", autospec=True, side_effect=Axes.set_ylabel
        ) as ylabel,
        patch.object(
            Axes, "set_xlabel", autospec=True, side_effect=Axes.set_xlabel
        ) as xlabel,
    ):
        _render_png(
            data,
            (4, 1),
            "7d",
            mode=mode,
            value_unit="kW",
            interval_label="Hourly",
            cycle="year",
        )
    fig = build_figure(
        data,
        (4, 1),
        "7d",
        mode=mode,
        value_unit="kW",
        interval_label="Hourly",
        cycle="year",
    )
    assert ylabel.call_args.args[1] == fig.layout.yaxis.title.text == label
    assert xlabel.call_args.args[1] == fig.layout.xaxis.title.text


@pytest.mark.parametrize(
    ("start", "hours"),
    [
        (datetime(2026, 10, 24, 22, 30, tzinfo=timezone.utc), ["02:00", "02:00"]),
        (datetime(2026, 3, 28, 22, 30, tzinfo=timezone.utc), ["01:00", "03:00"]),
    ],
)
def test_dst_coordinates(start: datetime, hours: list[str]) -> None:
    """Compare actual PNG line coordinates and Plotly UTC timestamps."""
    pytest.importorskip("plotly")
    from matplotlib import dates as mdates
    from matplotlib.figure import Figure

    times = [start + timedelta(hours=i) for i in range(7)]
    data = {"Meter": [(dt, float(i)) for i, dt in enumerate(times)]}
    with patch.object(Figure, "savefig", autospec=True) as save:
        _render_png(data, (3, 1), "7h", tz="Europe/Berlin")
    ax = save.call_args.args[0].axes[0]
    png_times = mdates.num2date(ax.lines[0].get_xdata(orig=False), tz=timezone.utc)
    browser = build_figure(data, (3, 1), "7h", tz="Europe/Berlin")
    html_times = [
        datetime.fromisoformat(x).replace(tzinfo=timezone.utc)
        for x in browser.data[0].x
    ]
    assert png_times == html_times == times
    labels = [tick.get_text() for tick in ax.get_xticklabels()]
    assert all(
        any(hour in label and offset in label for label in labels)
        for hour, offset in zip(
            hours,
            ["+0200", "+0100"] if start.month == 10 else ["+0100", "+0200"],
            strict=True,
        )
    )
    if start.month == 3:
        assert not any("02:00" in label for label in labels)
    else:
        hover = browser.data[0].customdata
        assert "02:30" in hover[2] and "+0200" in hover[2]
        assert "02:30" in hover[3] and "+0100" in hover[3]


@pytest.mark.parametrize("backend", ["png", "plotly"])
@pytest.mark.parametrize(
    ("baseline", "expected"),
    [
        ("start", [100, 200, 400]),
        ("end", [25, 50, 100]),
        ("2026-01-03", [50, 100, 200]),
    ],
)
def test_indexed_baselines(backend, baseline, expected):
    data = {"A": [(START + timedelta(days=i), 2**i) for i in range(3)]}
    if backend == "png":
        with patch.object(Axes, "plot", autospec=True, side_effect=Axes.plot) as plot:
            _render_png(
                data,
                (4, 1),
                "3d",
                mode="indexed",
                baseline=baseline,
                tz="Europe/Berlin",
            )
            axis, _, values = plot.call_args.args
            label = axis.get_ylabel()
    else:
        pytest.importorskip("plotly")
        fig = build_figure(
            data, (4, 1), "3d", mode="indexed", baseline=baseline, tz="Europe/Berlin"
        )
        values = fig.data[0].y
        label = fig.layout.yaxis.title.text
    assert list(values) == expected
    assert label == f"% of {baseline}"


def test_independent_baselines_and_gaps():
    from termseries.chart.transforms import prepare_series

    later = START + timedelta(days=4)
    data = {"A": [(START, 2), (later, 8)], "B": [(START, 3)]}
    end = prepare_series(data, "indexed", timezone.utc, baseline="end")
    assert end == {"A": [(START, 25), (later, 100)], "B": [(START, 100)]}
    data["B"].extend([(START + timedelta(days=1), float("nan")), (later, 6)])
    dated = prepare_series(data, "indexed", timezone.utc, baseline="2026-01-02")
    assert dated["B"][0][1] == 50
    assert dated["A"] == end["A"]
    with pytest.raises(ValueError, match="A:.*baseline"):
        prepare_series(data, "indexed", timezone.utc, baseline="2027-01-01")
    data["B"].append((later + timedelta(days=1), 0))
    with pytest.raises(ValueError, match="B:.*baseline"):
        prepare_series(data, "indexed", timezone.utc, baseline="end")
