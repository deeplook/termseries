"""A second y-axis on the right: shared validation, labels and the PNG renderer."""

from __future__ import annotations

from datetime import timezone
from typing import Any
from unittest.mock import patch

import matplotlib.pyplot as plt
import pytest
from matplotlib.colors import to_hex

from termseries.chart import RIGHT_AXIS_MODES, prepare_chart, split_right_axis
from termseries.render import _render_png
from termseries.terminal import _png_dimensions
from tests.conftest import make_series

PRICE_VOLUME = {"price": make_series(base=60000.0), "volume": make_series(base=1200.0)}


def chart(mode: str = "absolute", **options: Any) -> Any:
    return prepare_chart(
        PRICE_VOLUME, mode, timezone.utc, "UTC", "USD", "Daily", None, None, **options
    )


class TestSplitRightAxis:
    def test_keeps_series_order_and_ignores_an_empty_selection(self) -> None:
        names = ["a", "b", "c"]
        assert split_right_axis(names, ["c", "a"], "absolute") == ("a", "c")
        assert split_right_axis(names, [], "indexed") == ()

    def test_rejects_unknown_names_and_lists_the_available_ones(self) -> None:
        with pytest.raises(ValueError, match=r"not found: nope \(available: a, b\)"):
            split_right_axis(["a", "b"], ["nope"], "absolute")

    def test_keeps_at_least_one_series_on_the_left(self) -> None:
        with pytest.raises(ValueError, match="At least one series"):
            split_right_axis(["a", "b"], ["a", "b"], "absolute")

    @pytest.mark.parametrize("mode", ["indexed", "drawdown", "returns", "relative"])
    def test_rejects_unit_free_modes(self, mode: str) -> None:
        with pytest.raises(ValueError, match="requires mode absolute, log"):
            split_right_axis(["a", "b"], ["b"], mode)


class TestPrepareChart:
    def test_without_right_axis_nothing_changes(self) -> None:
        spec = chart()
        assert spec.right == ()
        assert spec.right_ylabel is None
        assert spec.ylabel == "Close (USD)"

    def test_right_axis_defaults_to_the_value_unit(self) -> None:
        spec = chart(right=["volume"])
        assert spec.right == ("volume",)
        assert spec.right_ylabel == "Close (USD)"

    @pytest.mark.parametrize(
        "mode,left,right",
        [
            ("absolute", "Close (USD)", "shares"),
            ("log", "Close (USD, log)", "shares (log)"),
            ("cumulative", "Cumulative (USD)", "Cumulative (shares)"),
            ("delta", "Daily change (USD)", "Daily change (shares)"),
        ],
    )
    def test_each_axis_is_labelled_with_its_own_unit(
        self, mode: str, left: str, right: str
    ) -> None:
        assert mode in RIGHT_AXIS_MODES
        spec = chart(mode, right=["volume"], right_unit="shares")
        assert (spec.ylabel, spec.right_ylabel) == (left, right)

    def test_values_are_not_converted(self) -> None:
        spec = chart(right=["volume"], right_unit="shares")
        assert [v for _, v in spec.series["volume"]] == [
            v for _, v in PRICE_VOLUME["volume"]
        ]

    def test_right_unit_requires_right_series(self) -> None:
        with pytest.raises(ValueError, match="requires right-axis series"):
            chart(right_unit="shares")


class TestRenderPng:
    def render(self, **options: Any) -> tuple[bytes, Any]:
        """Render and keep the figure open for inspection."""
        figures: list[Any] = []
        with patch("termseries.render.figure.plt.close", figures.append):
            png = _render_png(
                PRICE_VOLUME, (4, 1), "5d", theme="dark", save_dpi=50, **options
            )
        return png, figures[0]

    def test_draws_the_selected_series_on_a_twin_axis(self) -> None:
        png, fig = self.render(right=("volume",), right_unit="shares")
        try:
            assert _png_dimensions(png) == (600, 150)
            left, right = fig.axes
            assert [line.get_label() for line in left.get_lines()] == ["price"]
            assert [line.get_label() for line in right.get_lines()] == [
                "volume (right)"
            ]
            assert left.get_ylabel() == "Close (USD)"
            assert right.get_ylabel() == "shares"
            assert right.yaxis.get_label_position() == "right"
            # Colors continue the cycle instead of restarting on the twin axis.
            colors = {
                to_hex(line.get_color()) for ax in fig.axes for line in ax.get_lines()
            }
            assert len(colors) == 2
            legend = right.get_legend()
            assert [text.get_text() for text in legend.get_texts()] == [
                "price",
                "volume (right)",
            ]
        finally:
            plt.close(fig)

    def test_log_mode_scales_both_axes(self) -> None:
        _, fig = self.render(mode="log", right=("volume",))
        try:
            assert [ax.get_yscale() for ax in fig.axes] == ["log", "log"]
        finally:
            plt.close(fig)

    def test_without_right_axis_there_is_one_axes(self) -> None:
        _, fig = self.render()
        try:
            assert len(fig.axes) == 1
            assert fig.axes[0].get_legend() is not None
        finally:
            plt.close(fig)

    def test_no_legend_with_a_right_axis(self) -> None:
        _, fig = self.render(right=("volume",), show_legend=False)
        try:
            assert all(ax.get_legend() is None for ax in fig.axes)
        finally:
            plt.close(fig)

    def test_unknown_right_series_is_an_error(self) -> None:
        with pytest.raises(ValueError, match="not found: nope"):
            _render_png(PRICE_VOLUME, (4, 1), "5d", right=("nope",))
