"""Tests for termseries.terminal.environment."""

from pathlib import Path

import pytest

from termseries.terminal.environment import (
    _detect_dark_terminal,
    _is_docker,
    _is_iterm2,
    _is_kitty,
    _is_sixel_terminal,
    _is_ssh_session,
)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


@pytest.mark.usefixtures("_clean_env")
class TestIsKitty:
    def test_xterm_kitty(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("TERM", "xterm-kitty")
        assert _is_kitty() is True

    def test_term_program_kitty(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("TERM_PROGRAM", "kitty")
        assert _is_kitty() is True

    def test_neither(self) -> None:
        assert _is_kitty() is False

    def test_other_term(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("TERM", "xterm-256color")
        assert _is_kitty() is False

    def test_xterm_kitty_suffix(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("TERM", "xterm-kitty-direct")
        assert _is_kitty() is True


@pytest.mark.usefixtures("_clean_env")
class TestIsIterm2:
    def test_term_program(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("TERM_PROGRAM", "iTerm.app")
        assert _is_iterm2() is True

    def test_lc_terminal(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("LC_TERMINAL", "iTerm2")
        assert _is_iterm2() is True

    def test_session_id(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("ITERM_SESSION_ID", "w0t0p0:GUID")
        assert _is_iterm2() is True

    def test_none(self) -> None:
        assert _is_iterm2() is False


@pytest.mark.usefixtures("_clean_env")
class TestIsSixelTerminal:
    def test_wezterm(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("TERM_PROGRAM", "WezTerm")
        assert _is_sixel_terminal() is True

    def test_vscode(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("TERM_PROGRAM", "vscode")
        assert _is_sixel_terminal() is True

    def test_foot(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("TERM", "foot")
        assert _is_sixel_terminal() is True

    def test_foot_extra(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("TERM", "foot-extra")
        assert _is_sixel_terminal() is True

    def test_mlterm(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("TERM", "mlterm")
        assert _is_sixel_terminal() is True

    def test_xterm_exact_not_matched(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Plain xterm is usually built without Sixel support; don't assume it."""
        monkeypatch.setenv("TERM", "xterm")
        assert _is_sixel_terminal() is False

    def test_xterm_256color_not_matched(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("TERM", "xterm-256color")
        assert _is_sixel_terminal() is False

    def test_none(self) -> None:
        assert _is_sixel_terminal() is False


@pytest.mark.usefixtures("_clean_env")
class TestIsSshSession:
    def test_ssh_connection(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("SSH_CONNECTION", "1.2.3.4 12345 5.6.7.8 22")
        assert _is_ssh_session() is True

    def test_ssh_client(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("SSH_CLIENT", "1.2.3.4 12345 22")
        assert _is_ssh_session() is True

    def test_no_ssh(self) -> None:
        assert _is_ssh_session() is False


class TestIsDocker:
    def test_inside_docker(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        dockerenv = tmp_path / ".dockerenv"
        dockerenv.touch()
        monkeypatch.setattr(
            "termseries.terminal.environment.Path", lambda p: tmp_path / p.lstrip("/")
        )
        assert _is_docker() is True

    def test_outside_docker(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            "termseries.terminal.environment.Path", lambda p: tmp_path / p.lstrip("/")
        )
        assert _is_docker() is False


@pytest.mark.usefixtures("_clean_env")
class TestDetectDarkTerminal:
    def test_theme_dark(self) -> None:
        assert _detect_dark_terminal("dark") is True

    def test_theme_light(self) -> None:
        assert _detect_dark_terminal("light") is False

    def test_colorfgbg_dark_bg(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("COLORFGBG", "15;0")
        assert _detect_dark_terminal("auto") is True

    def test_colorfgbg_light_bg(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("COLORFGBG", "0;15")
        assert _detect_dark_terminal("auto") is False

    def test_colorfgbg_three_parts(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("COLORFGBG", "15;0;0")
        assert _detect_dark_terminal("auto") is True

    def test_colorfgbg_invalid(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("COLORFGBG", "garbage")
        assert _detect_dark_terminal("auto") is True

    def test_iterm_profile_dark(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("ITERM_PROFILE", "Solarized Dark")
        assert _detect_dark_terminal("auto") is True

    def test_iterm_profile_light(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("ITERM_PROFILE", "Solarized Light")
        assert _detect_dark_terminal("auto") is False

    def test_auto_default_is_dark(self) -> None:
        assert _detect_dark_terminal("auto") is True
