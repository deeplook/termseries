"""Source-specific command parsing and fetch arguments."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from termseries.cli import app
from tests.cli.support import _FAKE_DATA, _FAKE_PNG, runner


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
