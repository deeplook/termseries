"""Rolling, anchored and explicit time ranges."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from termseries.cli import app
from termseries.timeseries.periods import past_window_bounds
from tests.cli.support import _FAKE_DATA, _FAKE_PNG, _plain, runner


class TestTimeRangeOptions:
    def test_last_is_the_canonical_rolling_window_option(self) -> None:
        with (
            patch(
                "termseries.cli.fetch_yahoo_series", return_value=_FAKE_DATA
            ) as fetch,
            patch("termseries.cli._render_png", return_value=_FAKE_PNG),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(app, ["yahoo", "FAKE", "--last", "2w"])

        assert result.exit_code == 0
        fetch.assert_called_once_with(["FAKE"], "2w", interval="auto", tz="UTC")

    def test_fixed_bounds_fetch_the_window_then_apply_it_inclusively(self) -> None:
        data = {
            "FAKE": [
                (datetime(2024, 1, 1, tzinfo=timezone.utc), 1.0),
                (datetime(2024, 1, 2, tzinfo=timezone.utc), 2.0),
                (datetime(2024, 1, 3, tzinfo=timezone.utc), 3.0),
            ]
        }
        captured: dict[str, object] = {}

        def render(series: object, *args: object, **kwargs: object) -> bytes:
            captured["series"] = series
            captured["xlim"] = kwargs["xlim"]
            return _FAKE_PNG

        with (
            patch("termseries.cli.fetch_yahoo_series", return_value=data) as fetch,
            patch("termseries.cli._render_png", side_effect=render),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(
                app,
                [
                    "yahoo",
                    "FAKE",
                    "--from",
                    "2024-01-02",
                    "--to",
                    "2024-01-03",
                ],
            )

        assert result.exit_code == 0
        assert past_window_bounds(fetch.call_args.args[1]) == (
            datetime(2024, 1, 2, tzinfo=timezone.utc),
            datetime(2024, 1, 3, 23, 59, 59, tzinfo=timezone.utc),
        )
        assert captured["series"] == {"FAKE": data["FAKE"][1:]}
        assert captured["xlim"] == (
            datetime(2024, 1, 2, tzinfo=timezone.utc),
            datetime(2024, 1, 3, 23, 59, 59, tzinfo=timezone.utc),
        )

    def test_open_ended_bound_uses_a_sized_duration_not_max(self) -> None:
        """Regression test: --from with no --to (so the window reaches
        "now") must not fetch range=max -- Yahoo silently coarsens
        interval=1d data to monthly/quarterly bars for range=max on
        long-lived tickers, even when the actual requested window is
        narrow. A day-count duration lets Yahoo pick a properly sized
        native range instead, so interval=1d is honored."""
        with (
            patch(
                "termseries.cli.fetch_yahoo_series", return_value=_FAKE_DATA
            ) as fetch,
            patch("termseries.cli._render_png", return_value=_FAKE_PNG),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(app, ["yahoo", "FAKE", "--from", "2020-01-01"])

        assert result.exit_code == 0
        fetch_period = fetch.call_args.args[1]
        assert fetch_period != "max"
        assert re.fullmatch(r"\d+d@\d+", fetch_period)

    def test_past_to_bound_fetches_that_window(self) -> None:
        """Yahoo's range parameter always ends today, so a past window has to
        name its dates."""
        data = {"FAKE": [(datetime(2020, 3, 1, tzinfo=timezone.utc), 100.0)]}
        with (
            patch("termseries.cli.fetch_yahoo_series", return_value=data) as fetch,
            patch("termseries.cli._render_png", return_value=_FAKE_PNG),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(
                app, ["yahoo", "FAKE", "--from", "2020-01-01", "--to", "2020-06-01"]
            )

        assert result.exit_code == 0
        assert past_window_bounds(fetch.call_args.args[1]) == (
            datetime(2020, 1, 1, tzinfo=timezone.utc),
            datetime(2020, 6, 1, 23, 59, 59, tzinfo=timezone.utc),
        )

    def test_year_only_to_bound_covers_the_whole_year(self) -> None:
        """Regression test: a ticker that only trades within the --to year
        (e.g. it IPO'd there) must not be dropped by --from 2025 --to 2026
        just because --to 2026 used to mean "2026-01-01T00:00:00"."""
        data = {
            "TSLA": [(datetime(2025, 6, 1, tzinfo=timezone.utc), 1.0)],
            "SPCX": [(datetime(2026, 3, 1, tzinfo=timezone.utc), 1.0)],
        }
        captured: dict[str, object] = {}

        def render(series: object, *args: object, **kwargs: object) -> bytes:
            captured["series"] = series
            return _FAKE_PNG

        with (
            patch("termseries.cli.fetch_yahoo_series", return_value=data),
            patch("termseries.cli._render_png", side_effect=render),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(
                app,
                ["yahoo", "TSLA", "SPCX", "--from", "2025", "--to", "2026"],
            )

        assert result.exit_code == 0, _plain(result.output)
        assert captured["series"] == data

    def test_last_cannot_be_combined_with_explicit_bounds(self) -> None:
        result = runner.invoke(
            app, ["yahoo", "FAKE", "--last", "7d", "--from", "2024-01-01"]
        )
        assert result.exit_code != 0
        assert "either --last or --from/--to" in _plain(result.output)

    def test_first_uses_the_earliest_returned_point_as_its_anchor(self) -> None:
        data = {
            "FAKE": [
                (datetime(2024, 1, 1, tzinfo=timezone.utc), 1.0),
                (datetime(2024, 1, 2, tzinfo=timezone.utc), 2.0),
                (datetime(2024, 1, 3, tzinfo=timezone.utc), 3.0),
            ]
        }
        captured: dict[str, object] = {}

        def render(series: object, *args: object, **kwargs: object) -> bytes:
            captured["series"] = series
            captured["xlim"] = kwargs["xlim"]
            return _FAKE_PNG

        with (
            patch("termseries.cli.fetch_yahoo_series", return_value=data) as fetch,
            patch("termseries.cli._render_png", side_effect=render),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(app, ["yahoo", "FAKE", "--first", "1d"])

        assert result.exit_code == 0
        fetch.assert_called_once_with(["FAKE"], "max", interval="auto", tz="UTC")
        assert captured["series"] == {"FAKE": data["FAKE"][:2]}
        assert captured["xlim"] == (
            datetime(2024, 1, 1, tzinfo=timezone.utc),
            datetime(2024, 1, 2, tzinfo=timezone.utc),
        )

    def test_first_cannot_be_combined_with_other_range_options(self) -> None:
        result = runner.invoke(
            app, ["yahoo", "FAKE", "--first", "7d", "--from", "2024-01-01"]
        )
        assert result.exit_code != 0
        assert "Use --first by itself" in _plain(result.output)


@pytest.mark.parametrize("flag", ["--last", "--first", "--from", "--to"])
@pytest.mark.parametrize("value", ["@window:oops", "@window:1:2", "3d@123"])
def test_internal_window_is_not_a_user_range(flag, value):
    result = runner.invoke(
        app, ["--no-config", "--dry-run", "yahoo", "AAPL", flag, value]
    )
    assert result.exit_code == 2, result.output


def test_interactive_extended_hours_rechecks_changed_period():
    with patch("termseries.cli._run_interactive") as run:
        result = runner.invoke(
            app,
            ["--no-config", "-i", "yahoo", "AAPL", "--extended-hours", "--from", "6d"],
        )
    assert result.exit_code == 0, result.output
    fetch = run.call_args.kwargs["fetch_fn"]
    with patch("termseries.sources.yahoo._fetch_chart") as chart:
        with pytest.raises(ValueError, match="intraday"):
            fetch(["AAPL"], "1mo")
        chart.assert_not_called()
