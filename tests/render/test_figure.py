"""PNG dimensions, chart modes, labels and figure lifecycle."""

import warnings
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pytest
from matplotlib.figure import Figure

from termseries.render import (
    _calendar_divider_locator,
    _display_series_name,
    _legend_layout,
    _render_png,
    _xtick_labels_fit_horizontally,
)
from termseries.terminal.geometry import _png_dimensions
from tests.conftest import make_series

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def test_trading_axis_png_uses_compressed_coordinates_and_local_ticks(
    monkeypatch,
) -> None:
    from termseries.timeseries.trading import TradingClock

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
    series = {"A": [(t("2026-11-25T10:00"), 1.0), (t("2026-11-27T10:00"), 2.0)]}
    captured = {}
    from termseries.render import figure as module

    original = module._save_png

    def inspect(fig, *args, **kwargs):
        ax = fig.axes[0]
        captured["x"] = list(ax.lines[0].get_xdata())
        captured["ticks"] = [tick.get_text() for tick in ax.get_xticklabels()]
        captured["xlabel"] = ax.get_xlabel()
        return original(fig, *args, **kwargs)

    monkeypatch.setattr(module, "_save_png", inspect)
    png = module._render_png(
        series,
        (4, 1),
        "5d",
        time_axis="trading",
        trading_clock=clock,
        tz="America/New_York",
    )
    assert png.startswith(b"\x89PNG")
    assert captured["x"] == [0, clock.position(t("2026-11-27T10:00"))]
    assert any("Nov 27" in label for label in captured["ticks"])
    assert "Trading time" in captured["xlabel"]


class TestRenderPng:
    def test_calendar_dividers_use_daily_lines_for_week_views(self) -> None:
        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        locator = _calendar_divider_locator(
            start, start + timedelta(days=7), timezone.utc
        )
        assert isinstance(locator, mdates.DayLocator)
        assert locator.tz is timezone.utc

    def test_calendar_dividers_adapt_to_visible_span(self) -> None:
        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        assert isinstance(
            _calendar_divider_locator(start, start + timedelta(hours=12), timezone.utc),
            mdates.HourLocator,
        )
        assert isinstance(
            _calendar_divider_locator(start, start + timedelta(days=90), timezone.utc),
            mdates.MonthLocator,
        )

    def test_xtick_labels_fit_horizontally_when_short_and_spaced_out(self) -> None:
        fig, ax = plt.subplots(figsize=(12, 4))
        dates = [datetime(2024, 1, d, tzinfo=timezone.utc) for d in range(1, 8)]
        ax.plot(dates, range(7))
        ax.xaxis.set_major_locator(mdates.DayLocator(interval=1))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%a"))
        try:
            assert _xtick_labels_fit_horizontally(fig, ax) is True
        finally:
            plt.close(fig)

    def test_xtick_labels_dont_fit_when_narrow_and_long(self) -> None:
        fig, ax = plt.subplots(figsize=(2, 1))
        dates = [datetime(2024, 1, d, tzinfo=timezone.utc) for d in range(1, 15)]
        ax.plot(dates, range(14))
        ax.xaxis.set_major_locator(mdates.DayLocator(interval=1))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m-%d"))
        try:
            assert _xtick_labels_fit_horizontally(fig, ax) is False
        finally:
            plt.close(fig)

    def test_xtick_labels_fit_with_fewer_than_two_labels(self) -> None:
        fig, ax = plt.subplots(figsize=(1, 1))
        ax.plot([1, 2, 3], [1, 2, 3])
        ax.set_xticks([2])
        ax.set_xticklabels(["only label"])
        try:
            assert _xtick_labels_fit_horizontally(fig, ax) is True
        finally:
            plt.close(fig)

    def test_display_series_name_truncates_long_label(self) -> None:
        name = "This is a deliberately long display label that should be truncated"
        assert _display_series_name(name).endswith("...")

    def test_legend_layout_keeps_compact_multi_series_inside(self) -> None:
        assert (
            _legend_layout(
                ["Alpha: Yes", "Beta: Yes", "Gamma: Yes", "Delta: Yes", "Epsilon: Yes"]
            )[0]
            == "inside-left"
        )

    def test_legend_layout_moves_long_labels_outside(self) -> None:
        placement, _cols, _rows = _legend_layout(
            ["This is a very long legend label", "Another very long legend label"] * 3
        )
        assert placement == "outside"

    def test_legend_layout_keeps_single_series_inside(self) -> None:
        assert (
            _legend_layout(["A long but single generic prediction market label: Yes"])[
                0
            ]
            == "inside-top-left"
        )

    def test_returns_valid_png(self) -> None:
        series = {"A": make_series()}
        png = _render_png(series, (4, 1), "7d")
        assert png[:8] == PNG_SIGNATURE

    def test_dimensions_match_ratio(self) -> None:
        series = {"A": make_series()}
        png = _render_png(series, (4, 1), "7d")
        w, h = _png_dimensions(png)
        assert w > 0 and h > 0
        assert w == 2400  # 12in * 200dpi

    def test_custom_title_overrides_auto_generated(self) -> None:
        series = {"A": make_series()}
        with patch("matplotlib.axes.Axes.set_title", autospec=True) as mock_set_title:
            _render_png(series, (4, 1), "7d", title="My Custom Title")
        mock_set_title.assert_called_once()
        assert mock_set_title.call_args.args[1] == "My Custom Title"

    def test_no_title_uses_auto_generated(self) -> None:
        series = {"A": make_series()}
        with patch("matplotlib.axes.Axes.set_title", autospec=True) as mock_set_title:
            _render_png(series, (4, 1), "7d")
        mock_set_title.assert_called_once()
        assert mock_set_title.call_args.args[1] != "My Custom Title"
        assert "7d" in mock_set_title.call_args.args[1]

    def test_legend_shown_by_default(self) -> None:
        series = {"A": make_series(), "B": make_series(base=50)}
        with patch("matplotlib.axes.Axes.legend", autospec=True) as mock_legend:
            _render_png(series, (4, 1), "7d")
        mock_legend.assert_called_once()

    def test_no_legend_skips_legend_call(self) -> None:
        series = {"A": make_series(), "B": make_series(base=50)}
        with patch("matplotlib.axes.Axes.legend", autospec=True) as mock_legend:
            _render_png(series, (4, 1), "7d", show_legend=False)
        mock_legend.assert_not_called()

    def test_no_legend_still_returns_valid_png(self) -> None:
        series = {"A": make_series()}
        png = _render_png(series, (4, 1), "7d", show_legend=False)
        assert png[:8] == PNG_SIGNATURE

    def test_mode_indexed(self) -> None:
        series = {"A": make_series()}
        png = _render_png(series, (4, 1), "7d", mode="indexed")
        assert png[:8] == PNG_SIGNATURE

    def test_mode_log(self) -> None:
        series = {"A": make_series()}
        png = _render_png(series, (4, 1), "7d", mode="log")
        assert png[:8] == PNG_SIGNATURE

    def test_mode_drawdown(self) -> None:
        series = {"A": make_series()}
        png = _render_png(series, (4, 1), "7d", mode="drawdown")
        assert png[:8] == PNG_SIGNATURE

    def test_mode_returns(self) -> None:
        series = {"A": make_series()}
        png = _render_png(series, (4, 1), "7d", mode="returns")
        assert png[:8] == PNG_SIGNATURE

    @pytest.mark.parametrize("mode", ["drawdown", "returns"])
    def test_zero_value_does_not_crash(self, mode: str) -> None:
        """A series that legitimately touches 0 must render, not raise."""
        from datetime import datetime, timezone

        series = {
            "A": [
                (datetime(2024, 1, 1, tzinfo=timezone.utc), 0.0),
                (datetime(2024, 1, 2, tzinfo=timezone.utc), 10.0),
                (datetime(2024, 1, 3, tzinfo=timezone.utc), 20.0),
            ]
        }
        png = _render_png(series, (4, 1), "7d", mode=mode)
        assert png[:8] == PNG_SIGNATURE

    def test_mode_relative(self) -> None:
        series = {"A": make_series(base=100), "B": make_series(base=50)}
        png = _render_png(series, (4, 1), "7d", mode="relative")
        assert png[:8] == PNG_SIGNATURE

    def test_mode_cumulative(self) -> None:
        series = {"A": make_series()}
        png = _render_png(series, (4, 1), "7d", mode="cumulative")
        assert png[:8] == PNG_SIGNATURE

    def test_mode_delta(self) -> None:
        series = {"A": make_series()}
        png = _render_png(series, (4, 1), "7d", mode="delta")
        assert png[:8] == PNG_SIGNATURE

    def test_relative_wrong_count(self) -> None:
        series = {"A": make_series()}
        with pytest.raises(ValueError, match="exactly 2"):
            _render_png(series, (4, 1), "7d", mode="relative")

    def test_relative_wrong_count_does_not_leak_figure(self) -> None:
        """A validation error after fig creation must still close the figure."""
        series = {"A": make_series()}
        open_before = len(plt.get_fignums())
        with pytest.raises(ValueError, match="exactly 2"):
            _render_png(series, (4, 1), "7d", mode="relative")
        assert len(plt.get_fignums()) == open_before

    def test_relative_no_overlap_does_not_leak_figure(self) -> None:
        from datetime import datetime, timezone

        series_a = [(datetime(2024, 1, 1, tzinfo=timezone.utc), 100.0)]
        series_b = [(datetime(2020, 1, 1, tzinfo=timezone.utc), 200.0)]
        open_before = len(plt.get_fignums())
        with pytest.raises(RuntimeError, match="No overlapping dates"):
            _render_png({"A": series_a, "B": series_b}, (4, 1), "7d", mode="relative")
        assert len(plt.get_fignums()) == open_before

    def test_empty_series(self) -> None:
        with pytest.raises(ValueError, match="No data"):
            _render_png({}, (4, 1), "7d")

    def test_multiple_series(self) -> None:
        series = {"X": make_series(base=10), "Y": make_series(base=200)}
        png = _render_png(series, (4, 1), "7d")
        assert png[:8] == PNG_SIGNATURE

    def test_many_long_series_do_not_emit_layout_warning(self) -> None:
        series = {
            (
                "candidate-alpha-with-a-very-long-generic-election-market-label:Yes"
            ): make_series(base=10),
            (
                "candidate-beta-with-a-very-long-generic-election-market-label:Yes"
            ): make_series(base=20),
            (
                "candidate-gamma-with-a-very-long-generic-election-market-label:Yes"
            ): make_series(base=30),
            (
                "candidate-delta-with-a-very-long-generic-election-market-label:Yes"
            ): make_series(base=40),
            (
                "candidate-epsilon-with-a-very-long-generic-election-market-label:Yes"
            ): make_series(base=50),
        }
        with warnings.catch_warnings(record=True) as record:
            warnings.simplefilter("always")
            png = _render_png(series, (4, 1), "30d")
        assert png[:8] == PNG_SIGNATURE
        assert not any("layout" in str(w.message).lower() for w in record)

    def test_custom_figsize(self) -> None:
        series = {"A": make_series()}
        png = _render_png(series, (4, 1), "7d", figsize=(8.0, 4.0))
        w, h = _png_dimensions(png)
        assert w == 1600  # 8in * 200dpi
        assert h == 800  # 4in * 200dpi

    def test_explicit_pixel_size_is_exact(self) -> None:
        series = {"A": make_series()}
        png = _render_png(
            series,
            (16, 9),
            "7d",
            figsize=(19.2, 10.8),
            save_dpi=100,
        )
        assert _png_dimensions(png) == (1920, 1080)

    def test_color_cycle(self) -> None:
        series = {"A": make_series()}
        png = _render_png(series, (4, 1), "7d", color_cycle="Dark2")
        assert png[:8] == PNG_SIGNATURE

    def test_value_unit(self) -> None:
        series = {"A": make_series()}
        png = _render_png(series, (4, 1), "7d", value_unit="C")
        assert png[:8] == PNG_SIGNATURE


class TestStyleFiles:
    def test_dark_style_loadable(self) -> None:
        plt.style.use("termseries.dark")

    def test_light_style_loadable(self) -> None:
        plt.style.use("termseries.light")

    def test_dark_sets_black_facecolor(self) -> None:
        with plt.style.context("termseries.dark"):
            assert plt.rcParams["figure.facecolor"] == "black"

    def test_light_sets_white_facecolor(self) -> None:
        with plt.style.context("termseries.light"):
            assert plt.rcParams["figure.facecolor"] == "white"

    def test_style_sets_dpi(self) -> None:
        with plt.style.context("termseries.dark"):
            assert plt.rcParams["figure.dpi"] == 200

    def test_style_override(self, tmp_path: pytest.TempPathFactory) -> None:
        override = tmp_path / "custom.mplstyle"
        override.write_text("figure.dpi: 100\n")
        series = {"A": make_series()}
        png = _render_png(series, (4, 1), "7d", style_override=override)
        from termseries.terminal.geometry import _png_dimensions

        w, _h = _png_dimensions(png)
        assert w == 1200  # 12in * 100dpi

    @pytest.mark.parametrize(
        "mode,count",
        [
            ("absolute", 1),
            ("absolute", 3),
            ("absolute", 6),
            ("absolute", 9),
            ("rank", 2),
        ],
    )
    def test_style_override_controls_text_sizes(self, tmp_path, mode, count) -> None:
        override = tmp_path / "custom.mplstyle"
        override.write_text(
            "legend.fontsize: 13\nxtick.labelsize: 14\nytick.labelsize: 15\n"
        )
        series = {f"Series {i}": make_series() for i in range(count)}
        sizes = []
        original_savefig = Figure.savefig

        def capture_sizes(fig, *args, **kwargs):
            ax = fig.axes[0]
            sizes.append(
                (
                    ax.get_legend().get_texts()[0].get_fontsize(),
                    ax.get_xticklabels()[0].get_fontsize(),
                    ax.get_yticklabels()[0].get_fontsize(),
                )
            )
            return original_savefig(fig, *args, **kwargs)

        with patch.object(Figure, "savefig", capture_sizes):
            _render_png(series, (4, 1), "7d", mode=mode, style_override=override)
        assert sizes and all(size == (13, 14, 15) for size in sizes)
