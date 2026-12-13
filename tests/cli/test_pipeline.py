"""Common execution, errors, interactive dispatch and caching."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from termseries.cli import app
from tests.cli.support import _FAKE_DATA, _FAKE_PNG, _plain, runner


@pytest.mark.parametrize(
    "argv,fetch_target",
    [
        (["yahoo", "FAKE"], "fetch_yahoo_series"),
        (["polymarket", "some-market"], "fetch_polymarket_series"),
        (["csv", "data.csv"], "fetch_csv_series"),
        (["hass", "sensor.x"], "fetch_hass_series"),
        (["obsidian", "some_dir:mood"], "fetch_obsidian_series"),
    ],
)
class TestDataCommandBehaviors:
    def test_fetch_error_exits_nonzero_with_message(
        self,
        argv: list[str],
        fetch_target: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """A fetch failure is reported and exits 1 for every data command."""
        monkeypatch.chdir(tmp_path)
        with (
            patch(
                f"termseries.cli.{fetch_target}",
                side_effect=RuntimeError("boom"),
            ),
            # hass resolves the unit before fetching; keep it off the network.
            patch("termseries.cli._detect_unit", return_value="value"),
            patch("termseries.cli._render_png", return_value=_FAKE_PNG),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(app, argv)
        assert result.exit_code == 1
        assert "Error: boom" in result.output

    def test_render_error_exits_nonzero_with_message_not_a_crash(
        self,
        argv: list[str],
        fetch_target: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """A _render_png failure (e.g. --mode relative with the wrong ticker
        count) must be reported cleanly too, not just fetch failures -- the
        render step used to be outside the try/except entirely."""
        monkeypatch.chdir(tmp_path)
        with (
            patch(f"termseries.cli.{fetch_target}", return_value=_FAKE_DATA),
            patch("termseries.cli._detect_unit", return_value="value"),
            patch(
                "termseries.cli._render_png",
                side_effect=ValueError("Relative mode requires exactly 2 series."),
            ),
            patch("termseries.cli._output_png"),
        ):
            result = runner.invoke(app, argv)
        assert result.exit_code == 1
        assert "Error: Relative mode requires exactly 2 series." in result.output

    def test_output_error_exits_nonzero_with_message_not_a_crash(
        self,
        argv: list[str],
        fetch_target: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """A _output_png failure (e.g. --output to a nonexistent directory)
        must be reported cleanly too -- the output step used to be outside
        the try/except entirely."""
        monkeypatch.chdir(tmp_path)
        with (
            patch(f"termseries.cli.{fetch_target}", return_value=_FAKE_DATA),
            patch("termseries.cli._detect_unit", return_value="value"),
            patch("termseries.cli._render_png", return_value=_FAKE_PNG),
            patch(
                "termseries.cli._output_png",
                side_effect=RuntimeError("Could not write to /no/such/dir/out.png"),
            ),
        ):
            result = runner.invoke(app, argv)
        assert result.exit_code == 1
        assert "Error: Could not write to /no/such/dir/out.png" in result.output

    def test_interactive_flag_launches_tui(
        self,
        argv: list[str],
        fetch_target: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """`-i` routes every data command to the TUI instead of rendering once."""
        monkeypatch.chdir(tmp_path)
        with (
            patch("termseries.cli._run_interactive") as run_tui,
            patch(f"termseries.cli.{fetch_target}", return_value=_FAKE_DATA),
            patch("termseries.cli._detect_unit", return_value="value"),
            patch("termseries.cli._render_png", return_value=_FAKE_PNG),
            patch("termseries.cli._output_png") as output,
        ):
            result = runner.invoke(app, ["-i", *argv])
        assert result.exit_code == 0
        run_tui.assert_called_once()
        # Interactive mode hands off to the TUI rather than the one-shot renderer.
        output.assert_not_called()

    def test_interactive_with_from_to_seeds_initial_range(
        self,
        argv: list[str],
        fetch_target: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """--from/--to with -i is forwarded into the TUI as a pre-seeded
        Period entry instead of being rejected."""
        monkeypatch.chdir(tmp_path)
        with (
            patch("termseries.cli._run_interactive") as run_tui,
            patch(f"termseries.cli.{fetch_target}", return_value=_FAKE_DATA),
            patch("termseries.cli._detect_unit", return_value="value"),
        ):
            result = runner.invoke(
                app, ["-i", *argv, "--from", "2024-01-01", "--to", "2024-06-01"]
            )
        assert result.exit_code == 0, _plain(result.output)
        run_tui.assert_called_once()
        assert (
            run_tui.call_args.kwargs["initial_range_label"] == "2024-01-01..2024-06-01"
        )
        assert run_tui.call_args.kwargs["initial_range"] == (
            datetime(2024, 1, 1, tzinfo=timezone.utc),
            datetime(2024, 6, 1, 23, 59, 59, tzinfo=timezone.utc),
        )

    def test_interactive_with_open_ended_from_keeps_range_end_none(
        self,
        argv: list[str],
        fetch_target: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Regression test: an omitted --to must stay None in the range
        forwarded to the TUI, not get frozen to the CLI-invocation-time
        "now" -- a frozen end quickly looks "in the past" to the TUI's own
        live re-fetch check, which then fetches period="max" instead of a
        properly sized window (and Yahoo silently coarsens interval=1d bars
        for range=max on long-lived tickers)."""
        monkeypatch.chdir(tmp_path)
        with (
            patch("termseries.cli._run_interactive") as run_tui,
            patch(f"termseries.cli.{fetch_target}", return_value=_FAKE_DATA),
            patch("termseries.cli._detect_unit", return_value="value"),
        ):
            result = runner.invoke(app, ["-i", *argv, "--from", "2022-01-01"])
        assert result.exit_code == 0, _plain(result.output)
        run_tui.assert_called_once()
        initial_range = run_tui.call_args.kwargs["initial_range"]
        assert initial_range[0] == datetime(2022, 1, 1, tzinfo=timezone.utc)
        assert initial_range[1] is None

    def test_interactive_with_first_still_rejected(
        self,
        argv: list[str],
        fetch_target: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """--first stays data-anchored (depends on the freshly fetched
        series' earliest timestamp), which doesn't fit the TUI's live
        re-fetch model the way a fixed --from/--to range does."""
        monkeypatch.chdir(tmp_path)
        with (
            patch(f"termseries.cli.{fetch_target}", return_value=_FAKE_DATA),
            patch("termseries.cli._detect_unit", return_value="value"),
        ):
            result = runner.invoke(app, ["-i", *argv, "--first", "30d"])
        assert result.exit_code != 0
        assert "--first cannot be used with --interactive" in _plain(result.output)


@pytest.mark.parametrize(
    ("source", "args", "compatible"),
    [
        ("yahoo", ["AAPL"], True),
        ("yahoo", ["AAPL"], False),
        ("csv", ["data.csv"], True),
        ("csv", ["data.csv", "--resample", "1d"], False),
        ("obsidian", ["notes"], True),
        ("hass", ["sensor.weight"], True),
        ("polymarket", ["example-market"], False),
        ("polymarket", ["example-market", "--interval", "1w"], True),
    ],
)
def test_source_declares_cache_compatibility(source, args, compatible):
    with (
        patch("termseries.cli._run_interactive") as run,
        patch("termseries.cli.expand_entities", return_value=["sensor.weight"]),
        patch("termseries.cli._detect_unit", return_value="kg"),
    ):
        result = runner.invoke(app, ["-i", source, *args])
    assert result.exit_code == 0, result.output
    policy = run.call_args.kwargs["cache_resolution"]
    # Yahoo's auto resolution changes for intraday requests; raw data does not.
    old, new = "1y", "3mo"
    if source == "yahoo" and not compatible:
        old, new = "1y", "1d"
    if source == "polymarket" and not compatible:
        old, new = "1w", "1d"
    assert (policy is not None and policy(old) == policy(new)) == compatible
