"""Terminal diagnostics and demo plots."""

from __future__ import annotations

import subprocess
import sys
from typing import Annotated

import typer

from termseries.cli.config import get_config
from termseries.cli.reports import capabilities_report, emit_json
from termseries.terminal.environment import (
    _is_docker,
    _is_ghostty,
    _is_iterm2,
    _is_kitty,
    _is_sixel_terminal,
    _is_ssh_session,
)
from termseries.terminal.geometry import _terminal_pixel_width

JsonOption = Annotated[bool, typer.Option("--json", help="Write a JSON report.")]


def capabilities(as_json: JsonOption = False) -> None:
    """List sources, modes, output formats and installed backends."""
    report = capabilities_report()
    if as_json:
        emit_json(**report)
        return
    typer.echo(f"termseries {report['version']}")
    for key in ("sources", "modes", "protocols", "panes"):
        values = report[key]
        if isinstance(values, (tuple, list)):
            typer.echo(f"{key.title()}: {', '.join(values)}")
    backends = report["backends"]
    if isinstance(backends, dict):
        for name, details in backends.items():
            state = "available" if details["available"] else "not installed"
            typer.echo(f"{name} ({details['format']}): {state}")
    html_panes = report["html_panes"]
    if isinstance(html_panes, dict):
        for name, details in html_panes.items():
            state = "available" if details["available"] else "not installed"
            typer.echo(f"{name} (html panes): {state}")


def info(as_json: JsonOption = False) -> None:
    """Show terminal environment and inline image protocol support."""
    import os

    from termseries.render.output import _inline_protocol
    from termseries.terminal.detect import detect_supported_image_protocols

    if as_json:
        # Even on a TTY, stdout must contain only JSON, never query bytes.
        hints = {
            "kitty": _is_kitty() or _is_ghostty(),
            "iterm2": _is_iterm2(),
            "sixel": _is_sixel_terminal(),
        }
        emit_json(
            stdout_is_tty=sys.stdout.isatty(),
            protocol_hints=hints,
            inline_protocol=_inline_protocol(hints) if sys.stdout.isatty() else None,
            ssh=_is_ssh_session(),
            docker=_is_docker(),
            terminal_pixel_width=_terminal_pixel_width(),
        )
        return
    probes = detect_supported_image_protocols()
    selected = _inline_protocol(probes)
    rows: list[tuple[str, bool | str]] = [
        ("stdout is a TTY", sys.stdout.isatty()),
        ("Kitty protocol", _is_kitty() or _is_ghostty()),
        ("Kitty protocol detect", probes["kitty"]),
        ("iTerm2 protocol", _is_iterm2()),
        ("iTerm2 protocol detect", probes["iterm2"]),
        ("Sixel protocol", _is_sixel_terminal()),
        ("Sixel protocol detect", probes["sixel"]),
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
    elif selected:
        print(f"Inline rendering: yes ({selected})")
    else:
        print("Inline rendering: no (no supported protocol detected)")


def demo_command(ctx: typer.Context) -> None:
    """Run four demo Yahoo Finance plots to showcase different modes."""
    opts = get_config(ctx)
    demo(*opts.preferences.flags, quiet=opts.automation.quiet)


def demo(*preferences: str, quiet: bool = False) -> None:
    """Run four demo Yahoo Finance plots to showcase different modes."""
    import shlex

    demos = [
        ["yahoo", "TSLA", "AAPL", "MSFT"],
        ["--mode", "indexed", "yahoo", "--period", "1mo", "TSLA", "AAPL", "MSFT"],
        ["--mode", "drawdown", "yahoo", "--period", "1y", "TSLA", "AAPL"],
        # Trading time rejects some modes, so set one over any inherited choice.
        ["--mode", "absolute", "yahoo", "--time-axis", "trading"]
        + ["--extended-hours", "--period", "3d", "--interval", "5m", "AAPL", "MSFT"],
    ]

    for i, chart in enumerate(demos, 1):
        args = [*preferences, *chart]
        if quiet:
            args.insert(0, "--quiet")
        else:
            cmd_display = f"termseries {shlex.join(args)}"
            print(f"\n{'=' * 60}")
            print(f"  Demo {i}/{len(demos)}: {cmd_display}")
            print(f"{'=' * 60}\n")
        subprocess.run([sys.executable, "-m", "termseries", *args])


def config(ctx: typer.Context, as_json: JsonOption = False) -> None:
    """Show chart preferences and where each value came from."""
    report = get_config(ctx).preferences
    if as_json:
        emit_json(
            source=report.source,
            settings={
                key: {
                    "value": value == "true" if key == "LEGEND" else value,
                    "origin": origin,
                }
                for key, value, origin in report.rows
            },
        )
        return
    typer.echo(f"Config file: {report.source}")
    for key, value, origin in report.rows:
        typer.echo(f"{key:<12} {value:<18} {origin}")
