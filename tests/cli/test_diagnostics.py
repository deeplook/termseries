"""Demo and terminal diagnostics."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from termseries.cli import app
from tests.cli.support import runner


class TestDemoCommand:
    def test_demo_runs_three_subprocesses(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The demo command shells out to three example invocations."""
        with patch("termseries.cli.subprocess.run") as run_mock:
            result = runner.invoke(app, ["demo"])
        assert result.exit_code == 0
        assert run_mock.call_count == 3
        assert "Demo 1/3" in result.output


class TestInfoCommand:
    def test_info_runs_and_shows_terminal_info(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The info command exits 0 and includes key labels in output."""
        with (
            patch("termseries.cli.supports_kitty_graphics", return_value=False),
            patch("termseries.cli.supports_iterm2_inline_images", return_value=False),
            patch("termseries.cli.supports_sixel", return_value=False),
        ):
            result = runner.invoke(app, ["info"])
        assert result.exit_code == 0
        assert "Terminal info" in result.output
        assert "Kitty protocol" in result.output
        assert "Inline rendering" in result.output

    def test_info_shows_env_vars_when_set(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Info command prints env vars that are set."""
        monkeypatch.setenv("TERM", "xterm-kitty")
        with (
            patch("termseries.cli.supports_kitty_graphics", return_value=True),
            patch("termseries.cli.supports_iterm2_inline_images", return_value=False),
            patch("termseries.cli.supports_sixel", return_value=False),
        ):
            result = runner.invoke(app, ["info"])
        assert "TERM=xterm-kitty" in result.output
