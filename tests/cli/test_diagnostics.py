"""Demo and terminal diagnostics."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from termseries.cli import app
from tests.cli.support import runner


class TestDemoCommand:
    def test_demo_runs_four_subprocesses(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The demo command shells out to four example invocations."""
        with patch("termseries.cli.subprocess.run") as run_mock:
            result = runner.invoke(app, ["demo"])
        assert result.exit_code == 0
        assert run_mock.call_count == 4
        assert "Demo 1/4" in result.output


class TestInfoCommand:
    def test_info_runs_and_shows_terminal_info(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The info command exits 0 and includes key labels in output."""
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
        result = runner.invoke(app, ["info"])
        assert "TERM=xterm-kitty" in result.output


@pytest.mark.parametrize("selected", ["kitty", None])
def test_info_on_tty(selected, capsys):
    from termseries.cli.commands.utility import info

    with (
        patch("sys.stdout.isatty", return_value=True),
        patch(
            "termseries.terminal.detect.detect_supported_image_protocols",
            return_value={"kitty": bool(selected), "sixel": False, "iterm2": False},
        ),
        patch("termseries.render.output._inline_protocol", return_value=selected),
        patch(
            "termseries.cli.commands.utility._terminal_pixel_width", return_value=800
        ),
    ):
        info()
    expected = "yes (kitty)" if selected else "no (no supported protocol detected)"
    assert f"Inline rendering: {expected}" in capsys.readouterr().out


def test_quiet_demo_propagates_quiet_flag():
    with patch("termseries.cli.subprocess.run") as run:
        result = runner.invoke(app, ["--no-config", "--quiet", "demo"])
    assert result.exit_code == 0, result.output
    assert result.stdout == ""
    assert run.call_count == 4
    assert all("--quiet" in call.args[0] for call in run.call_args_list)
