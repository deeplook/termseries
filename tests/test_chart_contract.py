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
    from termseries.chart import prepare_series

    noon = datetime(2026, 1, 5, 12).astimezone()
    later = noon + timedelta(hours=1)
    result = prepare_series(
        {"A": [(noon, 1.0), (later, 6.0)], "B": [(noon, 2.0)]}, "relative", None
    )
    assert result == {"A/B": [(noon.replace(hour=0), 3.0)]}
