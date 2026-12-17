"""Backend-independent numerical transformations."""

import math

import pytest

from termseries.chart.transforms import (
    _transform_cumulative,
    _transform_delta,
    _transform_drawdown,
    _transform_indexed,
    _transform_returns,
)


class TestTransforms:
    def test_indexed(self) -> None:
        xs = [1, 2, 3]
        _, ys = _transform_indexed(xs, [50, 75, 100])
        assert ys == [100.0, 150.0, 200.0]

    def test_indexed_empty(self) -> None:
        xs, ys = _transform_indexed([], [])
        assert xs == [] and ys == []

    def test_drawdown(self) -> None:
        xs = [1, 2, 3]
        _, ys = _transform_drawdown(xs, [100, 80, 90])
        assert ys == pytest.approx([0.0, -20.0, -10.0])

    def test_drawdown_empty(self) -> None:
        xs, ys = _transform_drawdown([], [])
        assert xs == [] and ys == []

    def test_returns(self) -> None:
        xs = [1, 2, 3]
        rx, ry = _transform_returns(xs, [100, 110, 99])
        assert rx == [2, 3]
        assert ry == pytest.approx([10.0, -10.0])

    def test_returns_empty(self) -> None:
        xs, ys = _transform_returns([], [])
        assert xs == [] and ys == []

    def test_returns_single(self) -> None:
        xs, ys = _transform_returns([1], [100])
        assert xs == [] and ys == []

    def test_cumulative(self) -> None:
        xs = [1, 2, 3]
        _, ys = _transform_cumulative(xs, [10, 20, 30])
        assert ys == [10, 30, 60]

    def test_cumulative_empty(self) -> None:
        xs, ys = _transform_cumulative([], [])
        assert xs == [] and ys == []

    def test_delta(self) -> None:
        xs = [1, 2, 3]
        dx, dy = _transform_delta(xs, [100, 110, 105])
        assert dx == [2, 3]
        assert dy == [10, -5]

    def test_delta_empty(self) -> None:
        xs, ys = _transform_delta([], [])
        assert xs == [] and ys == []

    def test_delta_single(self) -> None:
        xs, ys = _transform_delta([1], [100])
        assert xs == [] and ys == []

    # --- NaN propagation tests ---

    def test_indexed_nan_propagates(self) -> None:
        _, ys = _transform_indexed([1, 2, 3], [50, float("nan"), 100])
        assert ys[0] == 100.0
        assert math.isnan(ys[1])
        assert ys[2] == 200.0

    def test_returns_nan_propagates(self) -> None:
        _, ys = _transform_returns([1, 2, 3], [100, float("nan"), 110])
        assert math.isnan(ys[0])  # nan / 100
        assert math.isnan(ys[1])  # 110 / nan

    def test_delta_nan_propagates(self) -> None:
        _, ys = _transform_delta([1, 2, 3], [100, float("nan"), 110])
        assert math.isnan(ys[0])  # nan - 100
        assert math.isnan(ys[1])  # 110 - nan

    def test_drawdown_nan_skipped(self) -> None:
        _, ys = _transform_drawdown([1, 2, 3, 4], [100, float("nan"), 80, 90])
        assert ys[0] == pytest.approx(0.0)
        assert math.isnan(ys[1])
        assert ys[2] == pytest.approx(-20.0)  # peak stays at 100
        assert ys[3] == pytest.approx(-10.0)

    # --- zero-division guards (a legitimate 0 reading must not crash) ---

    def test_indexed_zero_base_yields_nan_not_crash(self) -> None:
        _, ys = _transform_indexed([1, 2, 3], [0, 10, 20])
        assert all(math.isnan(y) for y in ys)

    def test_drawdown_zero_peak_yields_nan_not_crash(self) -> None:
        _, ys = _transform_drawdown([1, 2, 3], [0, 0, 5])
        assert math.isnan(ys[0])
        assert math.isnan(ys[1])
        assert ys[2] == pytest.approx(0.0)  # peak became 5, at peak

    def test_returns_zero_prev_yields_nan_not_crash(self) -> None:
        _, ys = _transform_returns([1, 2, 3], [0, 10, 20])
        assert math.isnan(ys[0])  # 10 / 0
        assert ys[1] == pytest.approx(100.0)  # 20 / 10

    def test_cumulative_nan_skipped(self) -> None:
        _, ys = _transform_cumulative([1, 2, 3, 4], [10, float("nan"), 20, 30])
        assert ys[0] == 10
        assert math.isnan(ys[1])
        assert ys[2] == 30  # 10 + 20, NaN skipped
        assert ys[3] == 60  # 10 + 20 + 30
