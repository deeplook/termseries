"""Source-specific command parsing and fetch arguments."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from click.testing import Result

from termseries.cli import app
from tests.cli.support import _FAKE_DATA, _FAKE_PNG, _plain, runner


class TestYahooCommand:
    def test_output_filename_uses_resolved_tickers_not_raw_input(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Auto-filename must reflect the deduped/uppercased fetched tickers,
        not the raw (possibly duplicate, differently-cased) CLI arguments."""
        monkeypatch.chdir(tmp_path)
        fake_data = {"TSLA": [(datetime(2024, 1, 1, tzinfo=timezone.utc), 100.0)]}
        captured: dict[str, object] = {}

        def mock_output(
            png: object, names: object, ratio: object, period: object, **kwargs: object
        ) -> None:
            captured["names"] = names

        with (
            patch("termseries.cli.fetch_yahoo_series", return_value=fake_data),
            patch("termseries.cli._render_png", return_value=_FAKE_PNG),
            patch("termseries.cli._output_png", side_effect=mock_output),
        ):
            result = runner.invoke(app, ["yahoo", "tsla", "TSLA"])

        assert result.exit_code == 0
        # Raw input was ["tsla", "TSLA"] (duplicate, mixed case); the fetched/
        # rendered data only has one deduped "TSLA" series.
        assert captured["names"] == ["TSLA"]


class TestPolymarketCommand:
    def test_polymarket_command_wires_fetch_and_output(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The polymarket command passes Polymarket-specific options through."""
        monkeypatch.chdir(tmp_path)
        captured: dict[str, object] = {}

        def mock_output(
            png: object, names: object, ratio: object, period: object, **kwargs: object
        ) -> None:
            captured["names"] = names
            captured.update(kwargs)

        with (
            patch(
                "termseries.cli.fetch_polymarket_series", return_value=_FAKE_DATA
            ) as fetch_mock,
            patch("termseries.cli._render_png", return_value=_FAKE_PNG),
            patch("termseries.cli._output_png", side_effect=mock_output),
        ):
            result = runner.invoke(
                app,
                [
                    "polymarket",
                    "btc-150k",
                    "--period",
                    "7d",
                    "--outcome",
                    "no",
                    "--interval",
                    "1h",
                    "--fidelity",
                    "5",
                ],
            )

        assert result.exit_code == 0
        fetch_mock.assert_called_once_with(
            ["btc-150k"], "7d", outcome="no", interval="1h", fidelity=5, tz="UTC"
        )
        assert captured["names"] == ["FAKE"]


class TestCsvCommand:
    def test_csv_command_wires_fetch_and_output(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The csv command reads files and derives labels from the data
        returned by fetch_csv_series (which labels by file stem, or by
        stem.column when columns are selected)."""
        monkeypatch.chdir(tmp_path)
        captured: dict[str, object] = {}

        def mock_output(
            png: object, names: object, ratio: object, period: object, **kwargs: object
        ) -> None:
            captured["names"] = names

        with (
            patch(
                "termseries.cli.fetch_csv_series", return_value=_FAKE_DATA
            ) as fetch_mock,
            patch("termseries.cli._render_png", return_value=_FAKE_PNG),
            patch("termseries.cli._output_png", side_effect=mock_output),
        ):
            result = runner.invoke(
                app,
                [
                    "csv",
                    "temp.csv",
                    "--period",
                    "7d",
                    "--resample",
                    "1m",
                    "--aggregate",
                    "median",
                ],
            )

        assert result.exit_code == 0
        fetch_mock.assert_called_once_with(
            ["temp.csv"], "7d", tz="UTC", resample="1m", aggregate="median"
        )
        # Labels come from fetch_csv_series's returned keys.
        assert captured["names"] == ["FAKE"]


class TestHassCommand:
    def test_hass_command_wires_fetch_and_autodetects_unit(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The hass command auto-detects the unit when --unit is omitted."""
        monkeypatch.chdir(tmp_path)
        captured: dict[str, object] = {}

        def mock_render(*args: object, **kwargs: object) -> bytes:
            captured["value_unit"] = str(kwargs.get("value_unit"))
            return _FAKE_PNG

        with (
            patch(
                "termseries.cli.fetch_hass_series", return_value=_FAKE_DATA
            ) as fetch_mock,
            patch("termseries.cli._detect_unit", return_value="°C") as detect_mock,
            patch("termseries.cli._render_png", mock_render),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(
                app, ["hass", "sensor.temperature", "--period", "30d"]
            )

        assert result.exit_code == 0
        fetch_mock.assert_called_once_with(["sensor.temperature"], "30d", tz="UTC")
        detect_mock.assert_called_once_with("sensor.temperature")
        assert captured["value_unit"] == "°C"

    def test_global_tz_flag_is_threaded_to_fetch(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """--tz must reach fetch_hass_series, not just chart display."""
        monkeypatch.chdir(tmp_path)
        with (
            patch(
                "termseries.cli.fetch_hass_series", return_value=_FAKE_DATA
            ) as fetch_mock,
            patch("termseries.cli._detect_unit", return_value="value"),
            patch("termseries.cli._render_png", return_value=_FAKE_PNG),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(
                app,
                [
                    "--tz",
                    "America/Los_Angeles",
                    "hass",
                    "sensor.temperature",
                    "--period",
                    "ytd",
                ],
            )

        assert result.exit_code == 0
        fetch_mock.assert_called_once_with(
            ["sensor.temperature"], "ytd", tz="America/Los_Angeles"
        )

    def test_hass_interactive_also_autodetects_unit(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """`hass -i` must auto-detect the unit too, not just the one-shot path."""
        monkeypatch.chdir(tmp_path)
        with (
            patch("termseries.cli._run_interactive") as run_tui,
            patch("termseries.cli._detect_unit", return_value="°C") as detect_mock,
        ):
            result = runner.invoke(
                app, ["-i", "hass", "sensor.temperature", "--period", "30d"]
            )

        assert result.exit_code == 0
        detect_mock.assert_called_once_with("sensor.temperature")
        assert run_tui.call_args.kwargs["value_unit"] == "°C"

    def test_hass_last_max_anchors_xlim_to_now(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Like csv, hass's chart x-axis should reach "now" for --last max
        (not just tightly fit the returned data), so a sensor that stopped
        reporting shows up as a visible trailing gap instead of being
        silently rescaled away."""
        monkeypatch.chdir(tmp_path)
        data = {
            "Living Room": [
                (datetime(2024, 1, 1, tzinfo=timezone.utc), 20.0),
                (datetime(2024, 1, 2, tzinfo=timezone.utc), 21.0),
            ]
        }
        captured: dict[str, object] = {}

        def render(series: object, *args: object, **kwargs: object) -> bytes:
            captured["xlim"] = kwargs["xlim"]
            return _FAKE_PNG

        with (
            patch("termseries.cli.fetch_hass_series", return_value=data),
            patch("termseries.cli._detect_unit", return_value="°C"),
            patch("termseries.cli._render_png", side_effect=render),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(app, ["hass", "sensor.temperature", "--last", "max"])

        assert result.exit_code == 0
        xlim = captured["xlim"]
        assert xlim is not None
        start, end = xlim
        assert start == datetime(2024, 1, 1, tzinfo=timezone.utc)
        assert end > datetime(2024, 1, 2, tzinfo=timezone.utc)

    def test_hass_last_auto_leaves_xlim_unset(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """--last auto should tightly fit the data with no forced "now" edge."""
        monkeypatch.chdir(tmp_path)
        captured: dict[str, object] = {}

        def render(series: object, *args: object, **kwargs: object) -> bytes:
            captured["xlim"] = kwargs["xlim"]
            return _FAKE_PNG

        with (
            patch("termseries.cli.fetch_hass_series", return_value=_FAKE_DATA),
            patch("termseries.cli._detect_unit", return_value="°C"),
            patch("termseries.cli._render_png", side_effect=render),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(
                app, ["hass", "sensor.temperature", "--last", "auto"]
            )

        assert result.exit_code == 0
        assert captured["xlim"] is None


class TestCsvDefaultRange:
    @pytest.mark.parametrize(
        ("args", "fitted"), [([], True), (["--last", "max"], False)]
    )
    def test_axis_fits_the_data_unless_max_is_asked_for(
        self,
        args: list[str],
        fitted: bool,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """A file that ended long ago must not be squeezed to the left edge."""
        monkeypatch.chdir(tmp_path)
        Path("old.csv").write_text("2024-01-01T00:00:00Z,1\n2024-01-02T00:00:00Z,2\n")
        captured: dict[str, object] = {}

        def render(series: object, *_: object, **kwargs: object) -> bytes:
            captured["xlim"] = kwargs["xlim"]
            return _FAKE_PNG

        with (
            patch("termseries.cli._render_png", side_effect=render),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(app, ["csv", "old.csv", *args])

        assert result.exit_code == 0, result.output
        assert (captured["xlim"] is None) is fitted


class TestObsidianCommand:
    def test_obsidian_command_wires_fetch_and_output(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The obsidian command reads the dir:field arg through and derives
        labels from the data returned by fetch_obsidian_series."""
        monkeypatch.chdir(tmp_path)
        captured: dict[str, object] = {}

        def mock_output(
            png: object, names: object, ratio: object, period: object, **kwargs: object
        ) -> None:
            captured["names"] = names

        with (
            patch(
                "termseries.cli.fetch_obsidian_series", return_value=_FAKE_DATA
            ) as fetch_mock,
            patch("termseries.cli._render_png", return_value=_FAKE_PNG),
            patch("termseries.cli._output_png", side_effect=mock_output),
        ):
            result = runner.invoke(
                app,
                ["obsidian", f"{tmp_path}:mood", "--period", "30d"],
            )

        assert result.exit_code == 0
        fetch_mock.assert_called_once_with([f"{tmp_path}:mood"], "30d", tz="UTC")
        assert captured["names"] == ["FAKE"]


class TestHassAxesByUnit:
    TWO = {
        "Temp": _FAKE_DATA["FAKE"],
        "Humidity": _FAKE_DATA["FAKE"],
    }
    UNITS = {"Temp": "°C", "Humidity": "%"}

    def invoke(
        self,
        *options: str,
        units: dict[str, str] | None = None,
        lookup: Mock | None = None,
        after: tuple[str, ...] = (),
        data: dict[str, object] | None = None,
    ) -> tuple[Result, dict[str, object]]:
        captured: dict[str, object] = {}

        def mock_render(*args: object, **kwargs: object) -> bytes:
            captured.update(kwargs)
            return _FAKE_PNG

        lookup = lookup or Mock(return_value=self.UNITS if units is None else units)
        with (
            patch("termseries.cli.fetch_hass_series", return_value=data or self.TWO),
            patch("termseries.cli._detect_unit", return_value="°C"),
            patch("termseries.cli.hass_series_units", lookup),
            patch("termseries.cli._render_png", mock_render),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(
                app,
                ["--no-config", *options, "hass", "sensor.t", "sensor.h", *after],
            )
        return result, captured

    def test_two_units_get_an_axis_each(self) -> None:
        result, captured = self.invoke()
        assert result.exit_code == 0, result.output
        assert captured["right"] == ("Humidity",)
        assert captured["right_unit"] == "%"
        assert captured["value_unit"] == "°C"

    def test_a_single_unit_keeps_one_axis(self) -> None:
        result, captured = self.invoke(units={"Temp": "°C", "Humidity": "°C"})
        assert result.exit_code == 0, result.output
        assert "right" not in captured

    def test_more_than_two_units_keep_one_axis_and_say_so(self) -> None:
        three = {**self.TWO, "Power": _FAKE_DATA["FAKE"]}
        result, captured = self.invoke(
            units={"Temp": "°C", "Humidity": "%", "Power": "W"}, data=three
        )
        assert result.exit_code == 0, result.output
        assert "right" not in captured
        assert "more than two units" in _plain(result.output)

    def test_axes_single_turns_it_off(self) -> None:
        lookup = Mock(return_value=self.UNITS)
        result, captured = self.invoke("--axes", "single", lookup=lookup)
        assert result.exit_code == 0, result.output
        assert "right" not in captured
        lookup.assert_not_called()

    def test_an_explicit_right_choice_wins(self) -> None:
        lookup = Mock(return_value=self.UNITS)
        result, captured = self.invoke(
            "--right", "Temp", "--right-unit", "K", lookup=lookup
        )
        assert result.exit_code == 0, result.output
        assert captured["right"] == ("Temp",)
        assert captured["right_unit"] == "K"
        lookup.assert_not_called()

    def test_an_explicit_unit_means_one_unit(self) -> None:
        lookup = Mock(return_value=self.UNITS)
        result, captured = self.invoke(lookup=lookup, after=("--unit", "°C"))
        assert result.exit_code == 0, result.output
        assert "right" not in captured
        lookup.assert_not_called()

    def test_modes_without_a_unit_axis_say_why(self) -> None:
        result, captured = self.invoke("--mode", "indexed")
        assert result.exit_code == 0, result.output
        assert "right" not in captured
        assert "needs --mode absolute" in _plain(result.output)

    def test_a_failed_unit_lookup_does_not_fail_the_chart(self) -> None:
        result, captured = self.invoke(lookup=Mock(side_effect=RuntimeError("down")))
        assert result.exit_code == 0, result.output
        assert "right" not in captured
        assert "could not read the units" in _plain(result.output)

    def test_quiet_runs_print_no_notes(self) -> None:
        three = {**self.TWO, "Power": _FAKE_DATA["FAKE"]}
        result, _ = self.invoke(
            "--quiet", units={"Temp": "°C", "Humidity": "%", "Power": "W"}, data=three
        )
        assert result.exit_code == 0, result.output
        assert "Note:" not in _plain(result.output)

    def test_right_legend_loc_is_allowed_for_automatic_axes(self) -> None:
        result, captured = self.invoke("--right-legend-loc", "lower-left")
        assert result.exit_code == 0, result.output
        assert captured["right_legend_loc"] == "lower-left"


class TestHassStatistics:
    def invoke(self, *options: str) -> tuple[Result, Mock, Mock]:
        statistics = Mock(return_value=_FAKE_DATA)
        history = Mock(return_value=_FAKE_DATA)
        with (
            patch("termseries.cli.fetch_hass_statistics", statistics),
            patch("termseries.cli.fetch_hass_series", history),
            patch("termseries.cli._detect_unit", return_value="°C"),
            patch("termseries.cli.hass_series_units", return_value={}),
            patch("termseries.cli._render_png", return_value=_FAKE_PNG),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(
                app, ["--no-config", "hass", "sensor.t", "--last", "6mo", *options]
            )
        return result, statistics, history

    def test_statistics_replace_the_recorded_states(self) -> None:
        result, statistics, history = self.invoke("--statistics", "day")
        assert result.exit_code == 0, result.output
        history.assert_not_called()
        statistics.assert_called_once_with(
            ["sensor.t"], "6mo", tz="UTC", resolution="day", kind="mean"
        )
        assert "day mean statistics" in _plain(result.output)

    def test_a_statistics_type_is_passed_on(self) -> None:
        result, statistics, _ = self.invoke(
            "--statistics", "hour", "--statistics-type", "max"
        )
        assert result.exit_code == 0, result.output
        assert statistics.call_args.kwargs["kind"] == "max"
        assert statistics.call_args.kwargs["resolution"] == "hour"

    def test_without_the_option_the_recorded_states_are_used(self) -> None:
        result, statistics, history = self.invoke()
        assert result.exit_code == 0, result.output
        statistics.assert_not_called()
        history.assert_called_once()

    def test_a_statistics_type_needs_statistics(self) -> None:
        result, statistics, history = self.invoke("--statistics-type", "max")
        assert result.exit_code != 0
        assert "--statistics-type requires --statistics" in _plain(result.output)
        statistics.assert_not_called()
        history.assert_not_called()

    def test_unknown_periods_are_rejected(self) -> None:
        result, *_ = self.invoke("--statistics", "decade")
        assert result.exit_code != 0
