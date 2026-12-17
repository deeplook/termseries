"""Facts about the terminal and the session it runs in."""

from __future__ import annotations

import os
from pathlib import Path


def _is_kitty() -> bool:
    """Return True if running inside the Kitty terminal."""
    return (
        os.environ.get("TERM", "").startswith("xterm-kitty")
        or os.environ.get("TERM_PROGRAM", "").lower() == "kitty"
        or bool(os.environ.get("KITTY_WINDOW_ID"))
    )


def _is_ghostty() -> bool:
    """Return True if running inside the Ghostty terminal."""
    return (
        os.environ.get("TERM", "").startswith("xterm-ghostty")
        or os.environ.get("TERM_PROGRAM", "").lower() == "ghostty"
    )


def _is_iterm2() -> bool:
    """Return True if the current process appears to be running under iTerm2."""
    return (
        os.environ.get("TERM_PROGRAM") == "iTerm.app"
        or os.environ.get("LC_TERMINAL") == "iTerm2"
        or "ITERM_SESSION_ID" in os.environ
    )


def _is_sixel_terminal() -> bool:
    """Return True for terminals known to support Sixel graphics.

    Plain ``TERM=xterm`` is deliberately excluded: it's the default on most
    distro builds, which are compiled *without* Sixel support, so treating
    it as Sixel-capable would dump raw escape sequences to the vast
    majority of xterm users instead of falling back to a file.
    """
    term_program = os.environ.get("TERM_PROGRAM", "")
    if term_program in ("WezTerm", "vscode"):
        return True
    term = os.environ.get("TERM", "")
    return term.startswith("foot") or term.startswith("mlterm")


def _is_ssh_session() -> bool:
    """Return True if running inside an SSH session."""
    return bool(os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_CLIENT"))


def _is_docker() -> bool:
    """Return True if running inside a Docker container."""
    return Path("/.dockerenv").exists()


def _detect_dark_terminal(theme: str) -> bool:
    """Return True if the dark theme should be used.

    Parameters
    ----------
    theme:
        "dark" or "light" short-circuits immediately.
        "auto" runs heuristics (COLORFGBG, iTerm2 profile) and falls back to dark.
    """
    if theme == "dark":
        return True
    if theme == "light":
        return False

    # NO_COLOR signals the user wants minimal color; treat as light theme
    if "NO_COLOR" in os.environ:
        return False

    # auto: run heuristics
    colorfgbg = os.environ.get("COLORFGBG")
    if colorfgbg:
        parts = colorfgbg.split(";")
        try:
            bg = int(parts[-1])
        except ValueError:
            bg = None
        if bg is not None and 0 <= bg <= 15:
            return bg <= 8

    iterm_profile = (os.environ.get("ITERM_PROFILE") or "").lower()
    if "dark" in iterm_profile:
        return True
    return "light" not in iterm_profile
