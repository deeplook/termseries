"""A second y-axis on the right: shared validation, labels and the PNG renderer."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from unittest.mock import patch

import matplotlib.pyplot as plt
import pytest
from matplotlib.colors import to_hex
from matplotlib.legend import Legend

from termseries.chart.preparation import (
    RIGHT_AXIS_MODES,
    prepare_chart,
    split_right_axis,
)
from termseries.render import _render_png
from termseries.terminal.geometry import _png_dimensions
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
            assert [line.get_label() for line in right.get_lines()] == ["volume"]
            assert left.get_ylabel() == "Close (USD)"
            assert right.get_ylabel() == "shares"
            assert right.yaxis.get_label_position() == "right"
            # Colors continue the cycle instead of restarting on the twin axis.
            colors = {
                to_hex(line.get_color()) for ax in fig.axes for line in ax.get_lines()
            }
            assert len(colors) == 2
            # one legend per axis, each titled with its unit
            legends = [c for c in right.get_children() if isinstance(c, Legend)]
            assert sorted(
                (
                    legend.get_title().get_text(),
                    [t.get_text() for t in legend.get_texts()],
                )
                for legend in legends
            ) == [("Close (USD)", ["price"]), ("shares", ["volume"])]
        finally:
            plt.close(fig)

    def render_data(self, series: dict[str, Any], **options: Any) -> tuple[bytes, Any]:
        figures: list[Any] = []
        with patch("termseries.render.figure.plt.close", figures.append):
            png = _render_png(
                series, (4, 1), "10d", theme="dark", save_dpi=50, **options
            )
        # A retry with room below closes its figure first; the outer one is discarded.
        return png, figures[0]

    def test_legends_avoid_the_data(self) -> None:
        days = [datetime(2024, 1, 1 + i, tzinfo=timezone.utc) for i in range(10)]
        series = {
            "a": [(d, 10.0 - i) for i, d in enumerate(days)],  # top left is busy
            "b": [(d, float(i)) for i, d in enumerate(days)],  # top right is busy
        }
        png, fig = self.render_data(series, right=("b",), right_unit="shares")
        try:
            # Still one chart without extra height: both legends are inside.
            assert _png_dimensions(png) == (600, 150)
            legends = {
                legend.get_title().get_text(): legend
                for legend in fig.axes[-1].get_children()
                if isinstance(legend, Legend)
            }
            assert set(legends) == {"Close (USD)", "shares"}
            # The busy corners are not used: the falling line starts top left
            # and the rising one ends top right.
            assert legends["Close (USD)"]._loc != 2  # upper left
            assert legends["shares"]._loc != 1  # upper right
        finally:
            plt.close(fig)

    def test_dense_data_moves_the_legends_below_the_plot(self) -> None:
        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        days = [start + timedelta(days=i) for i in range(40)]
        series = {
            f"s{k}": [(d, float((i + k) % 2 * 9)) for i, d in enumerate(days)]
            for k in range(4)
        }
        png, fig = self.render_data(series, right=("s3",))
        try:
            width, height = _png_dimensions(png)
            assert height > 150  # the canvas grew to make room
            below = _render_png(
                series,
                (4, 1),
                "10d",
                theme="dark",
                save_dpi=50,
                right=("s3",),
                legends_below=True,
            )
            assert _png_dimensions(below) == (width, height)
        finally:
            plt.close(fig)

    def test_legends_below_use_one_row_when_they_fit(self) -> None:
        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        days = [start + timedelta(days=i) for i in range(40)]
        series = {
            f"s{k}": [(d, float((i + k) % 2 * 9)) for i, d in enumerate(days)]
            for k in range(6)
        }
        _, fig = self.render_data(series, right=("s3", "s4", "s5"))
        try:
            legends = [c for c in fig.axes[-1].get_children() if isinstance(c, Legend)]
            assert [legend._ncols for legend in legends] == [3, 3]  # one row each
            assert all(
                legend.get_window_extent().y1 < fig.axes[-1].get_window_extent().y0
                for legend in legends
            )
        finally:
            plt.close(fig)

    def test_legends_below_fit_a_fixed_size_figure(self) -> None:
        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        days = [start + timedelta(days=i) for i in range(40)]
        series = {
            f"s{k}": [(d, float((i + k) % 2 * 9)) for i, d in enumerate(days)]
            for k in range(6)
        }
        # A given size cannot grow: the plot gives up height instead.
        png, fig = self.render_data(
            series, right=("s3", "s4", "s5"), figsize=(9.48, 5.28)
        )
        try:
            assert _png_dimensions(png) == (474, 264)  # 50 dpi
            canvas = fig.get_window_extent()
            # The legends must clear the tick labels and the axis label too.
            labels_bottom = (
                fig.axes[0].xaxis.get_tightbbox(fig.canvas.get_renderer()).y0
            )
            legends = [c for c in fig.axes[-1].get_children() if isinstance(c, Legend)]
            assert len(legends) == 2
            for legend in legends:
                box = legend.get_window_extent()
                assert canvas.y0 <= box.y0 and box.y1 <= labels_bottom
                assert canvas.x0 <= box.x0 and box.x1 <= canvas.x1
        finally:
            plt.close(fig)

    def test_wide_legends_below_wrap_to_more_rows(self) -> None:
        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        days = [start + timedelta(days=i) for i in range(40)]
        series = {
            f"a.{'x' * 20}{k}": [
                (d, float((i + k) % 2 * 9)) for i, d in enumerate(days)
            ]
            for k in range(8)
        }
        right = tuple(list(series)[4:])
        png, fig = self.render_data(series, right=right)
        try:
            legends = [c for c in fig.axes[-1].get_children() if isinstance(c, Legend)]
            assert all(1 <= legend._ncols < 4 for legend in legends)
            canvas = fig.get_window_extent()
            assert all(
                canvas.x0 <= legend.get_window_extent().x0
                and legend.get_window_extent().x1 <= canvas.x1
                for legend in legends
            )
            assert _png_dimensions(png)[1] > 150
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


class TestLegendLocations:
    """``legend_loc`` and ``right_legend_loc`` fix where the legends go."""

    def draw(self, **options: Any) -> list[tuple[str, tuple[float, float]]]:
        """Each legend's title and its centre, in axes fractions."""
        figures: list[Any] = []
        with patch("termseries.render.figure.plt.close", figures.append):
            _render_png(
                PRICE_VOLUME, (4, 1), "5d", theme="dark", save_dpi=50, **options
            )
        fig = figures[-1]
        try:
            ax = fig.axes[-1]
            to_axes = ax.transAxes.inverted()
            fig.canvas.draw()
            found = []
            for legend in (c for c in ax.get_children() if isinstance(c, Legend)):
                box = to_axes.transform_bbox(
                    legend.get_window_extent(fig.canvas.get_renderer())
                )
                found.append(
                    (
                        legend.get_title().get_text(),
                        ((box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2),
                    )
                )
            return sorted(found)
        finally:
            plt.close(fig)

    def test_each_axis_legend_goes_to_its_corner(self) -> None:
        left, right = self.draw(
            right=("volume",),
            right_unit="shares",
            legend_loc="lower-right",
            right_legend_loc="upper-left",
        )
        assert left[0] == "Close (USD)" and left[1][0] > 0.5 and left[1][1] < 0.5
        assert right[0] == "shares" and right[1][0] < 0.5 and right[1][1] > 0.5

    def test_top_middle_and_bottom_keep_to_the_axis_side(self) -> None:
        left, right = self.draw(
            right=("volume",),
            right_unit="shares",
            legend_loc="bottom",
            right_legend_loc="middle",
        )
        assert left[1][0] < 0.5 and left[1][1] < 0.3
        assert right[1][0] > 0.5 and 0.3 < right[1][1] < 0.7

    def test_a_fixed_legend_pushes_the_automatic_one_away(self) -> None:
        # The automatic legend must not land on the fixed one, wherever it fits.
        (left, right) = self.draw(
            right=("volume",), right_unit="shares", legend_loc="upper-right"
        )
        assert left[1][0] > 0.5
        assert right[1][0] > 0.5 and right[1][1] < left[1][1] - 0.1

    def test_below_puts_both_under_the_plot(self) -> None:
        figures: list[Any] = []
        with patch("termseries.render.figure.plt.close", figures.append):
            _render_png(
                PRICE_VOLUME, (4, 1), "5d", right=("volume",), legend_loc="below"
            )
        fig = figures[-1]
        try:
            ax = fig.axes[-1]
            legends = [c for c in ax.get_children() if isinstance(c, Legend)]
            assert len(legends) == 2
            plot_bottom = ax.get_position().y0
            anchors = [
                legend.get_bbox_to_anchor().transformed(fig.transFigure.inverted())
                for legend in legends
            ]
            assert all(0 <= anchor.y0 < plot_bottom for anchor in anchors)
            assert anchors[0].x0 < 0.5 < anchors[1].x0
        finally:
            plt.close(fig)

    @pytest.mark.parametrize(
        "location,horizontal,vertical",
        [
            ("upper-left", "<", ">"),
            ("lower-right", ">", "<"),
            ("center-left", "<", "="),
        ],
    )
    def test_the_only_legend_goes_where_asked(
        self, location: str, horizontal: str, vertical: str
    ) -> None:
        figures: list[Any] = []
        with patch("termseries.render.figure.plt.close", figures.append):
            _render_png(PRICE_VOLUME, (4, 1), "5d", save_dpi=50, legend_loc=location)
        fig = figures[-1]
        try:
            ax = fig.axes[0]
            fig.canvas.draw()
            box = ax.transAxes.inverted().transform_bbox(
                ax.get_legend().get_window_extent(fig.canvas.get_renderer())
            )
            x, y = (box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2
            assert (x < 0.5) == (horizontal == "<")
            assert (
                (y > 0.6)
                if vertical == ">"
                else (y < 0.4)
                if vertical == "<"
                else (0.4 < y < 0.6)
            )
        finally:
            plt.close(fig)

    def test_below_makes_room_for_a_single_legend(self) -> None:
        auto = _png_dimensions(_render_png(PRICE_VOLUME, (4, 1), "5d", save_dpi=50))
        below = _png_dimensions(
            _render_png(PRICE_VOLUME, (4, 1), "5d", save_dpi=50, legend_loc="below")
        )
        assert below[0] == auto[0]
        assert below[1] > auto[1]  # the figure grows to hold the legend
