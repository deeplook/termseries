"""Terminal diagnostics and demo plots."""

from __future__ import annotations

import subprocess
import sys

import typer

from termseries.cli.config import get_config
from termseries.terminal import (
    _is_docker,
    _is_iterm2,
    _is_kitty,
    _is_sixel_terminal,
    _is_ssh_session,
    _terminal_pixel_width,
)


def info() -> None:
    """Show terminal environment and inline image protocol support."""
    import os

    from termseries.cli import (
        supports_iterm2_inline_images,
        supports_kitty_graphics,
        supports_sixel,
    )

    rows: list[tuple[str, bool | str]] = [
        ("stdout is a TTY", sys.stdout.isatty()),
        ("Kitty protocol", _is_kitty()),
        ("Kitty protocol detect", supports_kitty_graphics()),
        ("iTerm2 protocol", _is_iterm2()),
        ("iTerm2 protocol detect", supports_iterm2_inline_images()),
        ("Sixel protocol", _is_sixel_terminal()),
        ("Sixel protocol detect", supports_sixel()),
        ("SSH session", _is_ssh_session()),
        ("Docker container", _is_docker()),
        ("Terminal pixel width", str(_terminal_pixel_width() or "unknown")),
    ]

    label_w = max(len(label) for label, _ in rows)
    print("Terminal info:")
    for label, value in rows:
        mark = value if isinstance(value, str) else ("yes" if value else "no")
        print(f"  {label:<{label_w}}  {mark}")

    print()
    print("Environment:")
    for var in (
        "TERM",
        "TERM_PROGRAM",
        "LC_TERMINAL",
        "ITERM_SESSION_ID",
        "COLORTERM",
        "COLORFGBG",
        "SSH_CONNECTION",
        "SSH_CLIENT",
    ):
        val = os.environ.get(var)
        if val is not None:
            print(f"  {var}={val}")

    print()
    if not sys.stdout.isatty():
        print("Inline rendering: no (stdout is not a TTY)")
    elif _is_kitty():
        print("Inline rendering: yes (kitty)")
    elif _is_iterm2():
        print("Inline rendering: yes (iterm2)")
    elif _is_sixel_terminal():
        print("Inline rendering: yes (sixel)")
    else:
        print("Inline rendering: no (no supported protocol detected)")


def demo_command(ctx: typer.Context) -> None:
    """Run three demo Yahoo Finance plots to showcase different modes."""
    demo(*get_config(ctx).preferences.flags)


def demo(*preferences: str) -> None:
    """Run three demo Yahoo Finance plots to showcase different modes."""
    import shlex

    demos = [
        ["yahoo", "TSLA", "AAPL", "MSFT"],
        ["--mode", "indexed", "yahoo", "--period", "1mo", "TSLA", "AAPL", "MSFT"],
        ["--mode", "drawdown", "yahoo", "--period", "1y", "TSLA", "AAPL"],
    ]

    for i, chart in enumerate(demos, 1):
        args = [*preferences, *chart]
        cmd_display = f"termseries {shlex.join(args)}"
        print(f"\n{'=' * 60}")
        print(f"  Demo {i}/{len(demos)}: {cmd_display}")
        print(f"{'=' * 60}\n")
        subprocess.run([sys.executable, "-m", "termseries", *args])


def config(ctx: typer.Context) -> None:
    """Show chart preferences and where each value came from."""
    report = get_config(ctx).preferences
    typer.echo(f"Config file: {report.source}")
    for key, value, origin in report.rows:
        typer.echo(f"{key:<12} {value:<18} {origin}")
