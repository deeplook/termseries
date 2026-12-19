"""Global appearance, sizing and validation."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import Result

from termseries.cli import app
from tests.browser.support import needs_plotly
from tests.cli.support import _FAKE_DATA, _FAKE_PNG, _plain, runner


class TestThemeResolution:
    def test_invalid_theme_in_config_warns_and_falls_back_to_auto(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Invalid THEME in config emits a warning and resolves to 'auto'."""
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
        (tmp_path / ".termseries.env").write_text("THEME=midnight\n")

        captured: dict[str, str] = {}

        def mock_render(*args: object, **kwargs: object) -> bytes:
            captured["theme"] = str(kwargs.get("theme", "auto"))
            return _FAKE_PNG

        with (
            patch("termseries.cli.fetch_yahoo_series", return_value=_FAKE_DATA),
            patch("termseries.cli._render_png", mock_render),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(app, ["yahoo", "FAKE"])

        assert "midnight" in result.output, (
            f"Expected warning about 'midnight' in output, got: {result.output!r}"
        )
        assert captured.get("theme") == "auto"

    def test_cli_flag_overrides_config_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """--theme CLI flag takes precedence over config file value."""
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
        (tmp_path / ".termseries.env").write_text("THEME=light\n")

        captured: dict[str, str] = {}

        def mock_render(*args: object, **kwargs: object) -> bytes:
            captured["theme"] = str(kwargs.get("theme", ""))
            return _FAKE_PNG

        with (
            patch("termseries.cli.fetch_yahoo_series", return_value=_FAKE_DATA),
            patch("termseries.cli._render_png", mock_render),
            patch("termseries.cli._output_png"),
        ):
            runner.invoke(app, ["--theme", "dark", "yahoo", "FAKE"])

        assert captured.get("theme") == "dark"

    def test_config_file_overrides_auto_detection(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Config file THEME is used when no --theme flag is given."""
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
        (tmp_path / ".termseries.env").write_text("THEME=dark\n")

        captured: dict[str, str] = {}

        def mock_render(*args: object, **kwargs: object) -> bytes:
            captured["theme"] = str(kwargs.get("theme", ""))
            return _FAKE_PNG

        with (
            patch("termseries.cli.fetch_yahoo_series", return_value=_FAKE_DATA),
            patch("termseries.cli._render_png", mock_render),
            patch("termseries.cli._output_png"),
        ):
            runner.invoke(app, ["yahoo", "FAKE"])

        assert captured.get("theme") == "dark"


def test_trading_axis_option_rejects_csv_without_market_and_synthetic_modes() -> None:
    from typer.testing import CliRunner

    from termseries.cli.app import app

    runner = CliRunner()
    non_yahoo = runner.invoke(
        app, ["--no-config", "--dry-run", "csv", "--time-axis", "trading", "unused.csv"]
    )
    assert non_yahoo.exit_code != 0
    assert "--market" in non_yahoo.output  # a CSV has to say which market it follows
    synthetic = runner.invoke(
        app,
        [
            "--no-config",
            "--mode",
            "relative",
            "--dry-run",
            "yahoo",
            "--time-axis",
            "trading",
            "AAPL",
            "MSFT",
        ],
    )
    assert synthetic.exit_code != 0
    assert "mode" in synthetic.output.lower()
    default = runner.invoke(app, ["--no-config", "--dry-run", "yahoo", "AAPL"])
    assert default.exit_code == 0


def test_trading_axis_cli_creates_png_from_yahoo_sessions(
    tmp_path, monkeypatch
) -> None:
    from datetime import datetime, timezone

    from typer.testing import CliRunner

    import termseries.sources.yahoo as yahoo_module
    from termseries.cli.app import app
    from termseries.sources.yahoo import YahooChart

    def t(s: str) -> datetime:
        return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)

    def fake_chart(ticker, period, interval, **kwargs):
        def period_at(start, end):
            return [
                {"start": int(t(start).timestamp()), "end": int(t(end).timestamp())}
            ]

        meta = {
            "instrumentType": "EQUITY",
            "exchangeName": "NMS",
            "exchangeTimezoneName": "America/New_York",
            "tradingPeriods": {
                "pre": [
                    period_at("2026-11-25T09:00", "2026-11-25T14:30"),
                    period_at("2026-11-27T09:00", "2026-11-27T14:30"),
                ],
                "regular": [
                    period_at("2026-11-25T14:30", "2026-11-25T21:00"),
                    period_at("2026-11-27T14:30", "2026-11-27T18:00"),
                ],
                "post": [
                    period_at("2026-11-25T21:00", "2026-11-26T01:00"),
                    period_at("2026-11-27T18:00", "2026-11-28T01:00"),
                ],
            },
        }
        return YahooChart(
            [(t("2026-11-25T16:00"), 100.0), (t("2026-11-27T16:00"), 101.0)], meta
        )

    monkeypatch.setattr(yahoo_module, "_fetch_chart", fake_chart)
    kwargs_seen = {}
    from termseries import cli as cli_module

    original_render = cli_module._render_png

    def inspect_render(*args, **kwargs):
        kwargs_seen.update(kwargs)
        return original_render(*args, **kwargs)

    monkeypatch.setattr(cli_module, "_render_png", inspect_render)
    destination = tmp_path / "chart.png"
    result = CliRunner().invoke(
        app,
        [
            "--no-config",
            "--output",
            str(destination),
            "yahoo",
            "--time-axis",
            "trading",
            "--last",
            "1mo",
            "--interval",
            "5m",
            "AAPL",
        ],
    )
    assert result.exit_code == 0, result.output
    assert destination.read_bytes().startswith(b"\x89PNG")
    assert kwargs_seen["time_axis"] == "trading"
    assert kwargs_seen["trading_clock"] is not None


def test_trading_axis_cli_rejects_missing_historical_day(tmp_path, monkeypatch) -> None:
    from datetime import datetime, timezone

    from typer.testing import CliRunner

    import termseries.sources.yahoo as yahoo_module
    from termseries.cli.app import app
    from termseries.sources.yahoo import YahooChart

    def t(s):
        return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)

    def fake_chart(*args, **kwargs):
        def segment(start, end):
            return [
                {"start": int(t(start).timestamp()), "end": int(t(end).timestamp())}
            ]

        meta = {
            "instrumentType": "EQUITY",
            "exchangeName": "NMS",
            "exchangeTimezoneName": "America/New_York",
            "tradingPeriods": {
                "pre": [
                    segment("2026-11-25T09:00", "2026-11-25T14:30"),
                    segment("2026-11-30T09:00", "2026-11-30T14:30"),
                ],
                "regular": [
                    segment("2026-11-25T14:30", "2026-11-25T21:00"),
                    segment("2026-11-30T14:30", "2026-11-30T21:00"),
                ],
                "post": [
                    segment("2026-11-25T21:00", "2026-11-26T01:00"),
                    segment("2026-11-30T21:00", "2026-12-01T01:00"),
                ],
            },
        }
        return YahooChart(
            [(t("2026-11-25T16:00"), 100.0), (t("2026-11-30T16:00"), 101.0)], meta
        )

    monkeypatch.setattr(yahoo_module, "_fetch_chart", fake_chart)
    target = tmp_path / "bad.png"
    result = CliRunner().invoke(
        app,
        [
            "--no-config",
            "--output",
            str(target),
            "yahoo",
            "--time-axis",
            "trading",
            "--last",
            "1mo",
            "--interval",
            "5m",
            "AAPL",
        ],
    )
    assert result.exit_code != 0
    assert "incomplete" in result.output.lower()
    assert not target.exists()


def test_trading_axis_rejects_live_and_gap_paths() -> None:
    pytest.importorskip("plotly")
    from typer.testing import CliRunner

    from termseries.cli.app import app

    for flags in (
        ["--interactive"],
        ["--backend", "plotly", "--serve"],
        ["--backend", "plotly", "--controls"],
    ):
        result = CliRunner().invoke(
            app, ["--no-config", *flags, "yahoo", "--time-axis", "trading", "AAPL"]
        )
        assert result.exit_code != 0, flags
        assert "trading" in result.output.lower(), (flags, result.output)


class TestTitleOption:
    def test_default_omits_title_kwarg(self) -> None:
        """No --title given: _render_png isn't passed a title override."""
        captured: dict[str, object] = {"title": "sentinel"}

        def mock_render(*args: object, **kwargs: object) -> bytes:
            captured["title"] = kwargs.get("title")
            return _FAKE_PNG

        with (
            patch("termseries.cli.fetch_yahoo_series", return_value=_FAKE_DATA),
            patch("termseries.cli._render_png", mock_render),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(app, ["yahoo", "FAKE"])

        assert result.exit_code == 0
        assert captured["title"] is None

    def test_custom_title_passed_through(self) -> None:
        captured: dict[str, object] = {}

        def mock_render(*args: object, **kwargs: object) -> bytes:
            captured["title"] = kwargs.get("title")
            return _FAKE_PNG

        with (
            patch("termseries.cli.fetch_yahoo_series", return_value=_FAKE_DATA),
            patch("termseries.cli._render_png", mock_render),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(app, ["--title", "My Custom Title", "yahoo", "FAKE"])

        assert result.exit_code == 0
        assert captured["title"] == "My Custom Title"

    def test_custom_title_forwarded_to_interactive(self) -> None:
        with (
            patch("termseries.cli._run_interactive") as run_tui,
            patch("termseries.cli.fetch_yahoo_series", return_value=_FAKE_DATA),
        ):
            result = runner.invoke(
                app, ["--title", "Custom", "--interactive", "yahoo", "FAKE"]
            )

        assert result.exit_code == 0
        run_tui.assert_called_once()
        assert run_tui.call_args.kwargs["title"] == "Custom"


class TestLegendOption:
    def test_default_shows_legend(self) -> None:
        captured: dict[str, object] = {"show_legend": "sentinel"}

        def mock_render(*args: object, **kwargs: object) -> bytes:
            captured["show_legend"] = kwargs.get("show_legend")
            return _FAKE_PNG

        with (
            patch("termseries.cli.fetch_yahoo_series", return_value=_FAKE_DATA),
            patch("termseries.cli._render_png", mock_render),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(app, ["yahoo", "FAKE"])

        assert result.exit_code == 0
        assert captured["show_legend"] is True

    def test_no_legend_flag_disables_legend(self) -> None:
        captured: dict[str, object] = {}

        def mock_render(*args: object, **kwargs: object) -> bytes:
            captured["show_legend"] = kwargs.get("show_legend")
            return _FAKE_PNG

        with (
            patch("termseries.cli.fetch_yahoo_series", return_value=_FAKE_DATA),
            patch("termseries.cli._render_png", mock_render),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(app, ["--no-legend", "yahoo", "FAKE"])

        assert result.exit_code == 0
        assert captured["show_legend"] is False

    def test_no_legend_forwarded_to_interactive(self) -> None:
        with (
            patch("termseries.cli._run_interactive") as run_tui,
            patch("termseries.cli.fetch_yahoo_series", return_value=_FAKE_DATA),
        ):
            result = runner.invoke(
                app, ["--no-legend", "--interactive", "yahoo", "FAKE"]
            )

        assert result.exit_code == 0
        run_tui.assert_called_once()
        assert run_tui.call_args.kwargs["legend"] is False


class TestValidators:
    def test_validate_period_invalid_raises(self) -> None:
        """`_validate_period` with a garbage string raises BadParameter."""
        result = runner.invoke(app, ["--period", "xyz123", "yahoo", "FAKE"])
        assert result.exit_code != 0

    def test_validate_theme_invalid_raises(self) -> None:
        """`_validate_theme` with an unknown theme raises BadParameter."""
        result = runner.invoke(app, ["--theme", "neon", "yahoo", "FAKE"])
        assert result.exit_code != 0

    def test_validate_tz_invalid_iana_name_raises(self) -> None:
        """`_validate_tz` with a bogus IANA zone raises BadParameter cleanly,
        instead of crashing deep inside rendering with ZoneInfoNotFoundError."""
        result = runner.invoke(app, ["--tz", "Not/ARealZone", "yahoo", "FAKE"])
        assert result.exit_code != 0
        assert "Traceback" not in result.output

    def test_validate_tz_accepts_utc_local_and_iana(self) -> None:
        for value in ("UTC", "local", "Europe/Berlin"):
            result = runner.invoke(app, ["--tz", value, "--version"])
            assert result.exit_code == 0

    def test_version_flag(self) -> None:
        """--version prints the version string and exits 0."""
        result = runner.invoke(app, ["--version"])
        assert result.exit_code == 0
        assert "termseries" in result.output


class TestPixelSizeOptions:
    def test_width_infers_height_from_ratio(self) -> None:
        captured: dict[str, object] = {}

        def render(*args: object, **kwargs: object) -> bytes:
            captured["ratio"] = args[1]
            captured.update(kwargs)
            return _FAKE_PNG

        with (
            patch("termseries.cli.fetch_yahoo_series", return_value=_FAKE_DATA),
            patch("termseries.cli._render_png", side_effect=render),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(
                app, ["--ratio", "16:9", "--width", "1920", "yahoo", "FAKE"]
            )

        assert result.exit_code == 0, result.output
        assert captured["figsize"] == (19.2, 10.8)
        assert captured["ratio"] == (16, 9)
        assert captured["save_dpi"] == 100
        assert "pixel_size" not in captured

    def test_height_infers_width_from_ratio(self) -> None:
        captured: dict[str, object] = {}

        def render(*args: object, **kwargs: object) -> bytes:
            captured.update(kwargs)
            return _FAKE_PNG

        with (
            patch("termseries.cli.fetch_yahoo_series", return_value=_FAKE_DATA),
            patch("termseries.cli._render_png", side_effect=render),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(
                app, ["--ratio", "16:9", "--height", "1080", "yahoo", "FAKE"]
            )

        assert result.exit_code == 0, result.output
        assert captured["figsize"] == (19.2, 10.8)
        assert captured["save_dpi"] == 100

    def test_both_dimensions_allow_custom_ratio_without_ratio_option(self) -> None:
        captured: dict[str, object] = {}

        def render(*args: object, **kwargs: object) -> bytes:
            captured["ratio"] = args[1]
            captured.update(kwargs)
            return _FAKE_PNG

        with (
            patch("termseries.cli.fetch_yahoo_series", return_value=_FAKE_DATA),
            patch("termseries.cli._render_png", side_effect=render),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(
                app,
                ["--width", "1920", "--height", "1080", "yahoo", "FAKE"],
            )

        assert result.exit_code == 0, result.output
        assert captured["figsize"] == (19.2, 10.8)
        assert captured["ratio"] == (16, 9)

    def test_explicit_ratio_rejects_conflicting_dimensions(self) -> None:
        result = runner.invoke(
            app,
            ["--ratio", "16:9", "--width", "1920", "--height", "1200", "yahoo", "FAKE"],
        )
        assert result.exit_code != 0
        assert "do not match --ratio" in result.output

    def test_pixel_dimensions_are_rejected_with_interactive(self) -> None:
        result = runner.invoke(
            app, ["--width", "1920", "--interactive", "yahoo", "FAKE"]
        )
        assert result.exit_code != 0
        assert "cannot be used with --interactive" in result.output


def test_terminal_ratio_fit_uses_window_dimensions() -> None:
    from types import SimpleNamespace

    with (
        patch("termseries.cli.fetch_yahoo_series", return_value=_FAKE_DATA),
        patch("termseries.cli._render_png", return_value=_FAKE_PNG) as render,
        patch("termseries.cli._output_png"),
        patch(
            "shutil.get_terminal_size",
            return_value=SimpleNamespace(columns=100, lines=31),
        ),
        patch(
            "textual_image._terminal.get_cell_size",
            return_value=SimpleNamespace(width=10, height=20),
        ),
    ):
        result = runner.invoke(app, ["--ratio", "fit", "yahoo", "FAKE"])
    assert result.exit_code == 0, result.output
    assert render.call_args.kwargs["figsize"] == (10.0, 6.0)
    assert render.call_args.kwargs["save_dpi"] == 100


@pytest.mark.parametrize(
    ("value", "seconds"),
    [("0", 0), ("30", 30), ("30s", 30), ("5m", 300), ("1h", 3600), ("1d", 86400)],
)
def test_reload_durations(value: str, seconds: int) -> None:
    with patch("termseries.cli._run_interactive") as run:
        result = runner.invoke(app, ["-i", "--reload", value, "yahoo", "AAPL"])
    assert result.exit_code == 0, result.output
    assert run.call_args.kwargs["reload_interval"] == seconds


@pytest.mark.parametrize(
    "value", ["-1", "0s", "0.5m", "1m30s", "1mo", "1y", "1H", "1 m"]
)
def test_reload_rejects_invalid_duration(value: str) -> None:
    result = runner.invoke(app, ["-i", "--reload", value, "yahoo", "AAPL"])
    assert result.exit_code != 0
    assert "positive integer seconds" in result.output


def test_reload_requires_live_output() -> None:
    result = runner.invoke(app, ["--reload", "1m", "yahoo", "AAPL"])
    assert result.exit_code != 0
    assert "--reload requires" in result.output


@pytest.mark.parametrize("source", ["yahoo", "polymarket"])
def test_reload_minimum_for_remote_sources(source: str) -> None:
    result = runner.invoke(app, ["-i", "--reload", "29", source, "AAPL"])
    assert result.exit_code != 0
    assert "at least 30s" in result.output


def test_local_sources_have_no_reload_minimum(tmp_path) -> None:
    path = tmp_path / "r.csv"
    path.write_text("timestamp,v\n2026-01-01,1\n")
    with patch("termseries.cli._run_interactive") as run:
        result = runner.invoke(app, ["-i", "--reload", "1", "csv", str(path)])
    assert result.exit_code == 0, result.output
    assert run.call_args.kwargs["reload_interval"] == 1


class TestRightAxis:
    TWO = {"price": _FAKE_DATA["FAKE"], "volume": _FAKE_DATA["FAKE"]}

    def invoke(self, *options: str) -> tuple[Result, dict[str, object]]:
        captured: dict[str, object] = {}

        def mock_render(*args: object, **kwargs: object) -> bytes:
            captured.update(kwargs)
            return _FAKE_PNG

        with (
            patch("termseries.cli.fetch_csv_series", return_value=self.TWO),
            patch("termseries.cli._render_png", mock_render),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(
                app, ["--no-config", *options, "csv", "data.csv", "--unit", "USD"]
            )
        return result, captured

    def test_flags_reach_the_renderer(self) -> None:
        result, captured = self.invoke("--right", "volume", "--right-unit", "shares")
        assert result.exit_code == 0, result.output
        assert captured["right"] == ("volume",)
        assert captured["right_unit"] == "shares"
        assert captured["value_unit"] == "USD"

    def test_right_unit_defaults_to_the_source_unit(self) -> None:
        result, captured = self.invoke("--right", "volume")
        assert result.exit_code == 0
        assert captured["right"] == ("volume",)
        assert "right_unit" not in captured

    def test_single_axis_charts_get_no_right_options(self) -> None:
        result, captured = self.invoke()
        assert result.exit_code == 0
        assert "right" not in captured and "right_unit" not in captured

    @pytest.mark.parametrize(
        "options,message",
        [
            (["--right-unit", "shares"], "--right-unit requires --right"),
            (["--mode", "indexed", "--right", "volume"], "--right requires --mode"),
            (["--right", "volume", "--right", "volume"], "names each series once"),
            (["--right", "volume", "-i"], "only available for one-shot charts"),
            (
                ["--backend", "plotly", "--controls", "--right", "volume"],
                "only available for one-shot charts",
            ),
        ],
    )
    def test_invalid_combinations(self, options: list[str], message: str) -> None:
        if "plotly" in options:
            pytest.importorskip("plotly")
        result, _ = self.invoke(*options)
        assert result.exit_code == 2
        assert message in _plain(result.output)

    def test_unknown_series_is_reported_without_a_traceback(self) -> None:
        with patch("termseries.cli.fetch_csv_series", return_value=self.TWO):
            result = runner.invoke(
                app,
                ["--no-config", "--right", "nope", "--output", "-", "csv", "data.csv"],
            )
        assert result.exit_code == 1
        assert "Right-axis series not found: nope" in result.output


@pytest.mark.parametrize(
    ("duration", "code"), [("2147483", 0), ("2147484", 2), ("30d", 2)]
)
@needs_plotly
def test_browser_timer_limit(duration, code):
    result = runner.invoke(
        app,
        [
            "--no-config",
            "--dry-run",
            "--backend",
            "plotly",
            "--serve",
            "--reload",
            duration,
            "yahoo",
            "AAPL",
        ],
    )
    assert result.exit_code == code, result.output
    if code:
        assert "2147483s" in result.output


class TestLegendLocations:
    TWO = {"price": _FAKE_DATA["FAKE"], "volume": _FAKE_DATA["FAKE"]}

    def invoke(self, *options: str) -> tuple[Result, dict[str, object]]:
        captured: dict[str, object] = {}

        def mock_render(*args: object, **kwargs: object) -> bytes:
            captured.update(kwargs)
            return _FAKE_PNG

        with (
            patch("termseries.cli.fetch_csv_series", return_value=self.TWO),
            patch("termseries.cli._render_png", mock_render),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(app, ["--no-config", *options, "csv", "data.csv"])
        return result, captured

    def test_auto_is_the_default_and_is_not_passed_on(self) -> None:
        result, captured = self.invoke()
        assert result.exit_code == 0, result.output
        assert "legend_loc" not in captured and "right_legend_loc" not in captured

    def test_flags_reach_the_renderer(self) -> None:
        result, captured = self.invoke(
            "--right",
            "volume",
            "--legend-loc",
            "lower-right",
            "--right-legend-loc",
            "top",
        )
        assert result.exit_code == 0, result.output
        assert captured["legend_loc"] == "lower-right"
        assert captured["right_legend_loc"] == "top"

    def test_a_single_axis_legend_location(self) -> None:
        result, captured = self.invoke("--legend-loc", "below")
        assert result.exit_code == 0, result.output
        assert captured["legend_loc"] == "below"

    def test_the_tui_receives_the_location(self) -> None:
        with (
            patch("termseries.cli.fetch_csv_series", return_value=self.TWO),
            patch("termseries.cli._run_interactive") as run,
        ):
            result = runner.invoke(
                app,
                ["--no-config", "-i", "--legend-loc", "top", "csv", "data.csv"],
            )
        assert result.exit_code == 0, result.output
        assert run.call_args.kwargs["legend_loc"] == "top"

    @pytest.mark.parametrize(
        "options,message",
        [
            (["--right-legend-loc", "top"], "--right-legend-loc requires --right"),
            (["--legend-loc", "top", "--no-legend"], "cannot be used with --no-legend"),
            (["--legend-loc", "top", "--mode", "rank"], "Legend locations cannot"),
            (
                [
                    "--right",
                    "volume",
                    "--legend-loc",
                    "below",
                    "--right-legend-loc",
                    "top",
                ],
                "below places both legends",
            ),
            (
                [
                    "--right",
                    "volume",
                    "--legend-loc",
                    "top",
                    "--right-legend-loc",
                    "upper-left",
                ],
                "both name upper-left",
            ),
            (
                ["--legend-loc", "top", "--backend", "plotly", "--controls"],
                "--legend-loc requires a one-shot",
            ),
            (["--legend-loc", "sideways"], "sideways"),
        ],
    )
    def test_rejects_unworkable_choices(self, options: list[str], message: str) -> None:
        result, _ = self.invoke(*options)
        assert result.exit_code != 0
        assert message in _plain(result.output)


@pytest.mark.parametrize(
    ("args", "source", "expected"),
    [
        ([], ["yahoo", "AAPL"], ("poll", 60)),
        (["--reload", "45"], ["yahoo", "AAPL"], ("poll", 45)),
        ([], ["csv", "data.csv"], ("files", 60)),
    ],
)
def test_watch_reaches_the_tui(args, source, expected) -> None:
    with patch("termseries.cli._run_interactive") as run:
        result = runner.invoke(app, ["--no-config", "-i", "--watch", *args, *source])
    assert result.exit_code == 0, result.output
    policy = run.call_args.kwargs["watch"]
    assert (policy.kind, policy.interval) == expected


def test_watch_hass_statistics() -> None:
    with (
        patch("termseries.cli._run_interactive") as run,
        patch("termseries.cli.expand_entities", side_effect=list),
        patch("termseries.cli._detect_unit", return_value="W"),
    ):
        result = runner.invoke(
            app,
            [
                "--no-config",
                "-i",
                "--watch",
                "hass",
                "sensor.power",
                "--statistics",
                "hour",
            ],
        )
    assert result.exit_code == 0, result.output
    assert run.call_args.kwargs["watch"].interval == 300


def test_watch_obsidian_only_explains(tmp_path) -> None:
    with patch("termseries.cli._run_interactive") as run:
        result = runner.invoke(
            app, ["--no-config", "-i", "--watch", "obsidian", f"{tmp_path}:weight"]
        )
    assert result.exit_code == 0, result.output
    assert "watch" not in run.call_args.kwargs
    assert "obsidian" in run.call_args.kwargs["watch_notice"]


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--watch", "yahoo", "AAPL"], "--watch requires --interactive"),
        (
            ["--watch", "--backend", "plotly", "--serve", "yahoo", "AAPL"],
            "For --serve, use --reload",
        ),
        (["-i", "--watch", "--reload", "0", "yahoo", "AAPL"], "--reload 0"),
        (["-i", "--watch", "--reload", "5", "csv", "data.csv"], "omit --reload"),
        (["-i", "--watch", "--reload", "5", "yahoo", "AAPL"], "at least 30s"),
    ],
)
def test_watch_rejects_conflicts(args: list[str], message: str) -> None:
    result = runner.invoke(app, ["--no-config", *args])
    assert result.exit_code == 2
    assert message in " ".join(_plain(result.output).replace("│", " ").split())


def test_watch_in_dry_run() -> None:
    args = ["--no-config", "--dry-run", "-i", "--watch", "yahoo", "AAPL"]
    result = runner.invoke(app, args)
    assert json.loads(result.stdout)["watch"] is True
