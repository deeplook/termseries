"""Deliver a rendered PNG: clipboard, inline protocols, a pane, a file or stdout."""

from __future__ import annotations

import sys
from collections.abc import Callable

from termseries.output import auto_output_filename
from termseries.terminal.clipboard import _copy_to_clipboard
from termseries.terminal.detect import detect_supported_image_protocols
from termseries.terminal.environment import (
    _is_docker,
    _is_ghostty,
    _is_iterm2,
    _is_kitty,
    _is_sixel_terminal,
    _is_ssh_session,
)
from termseries.terminal.geometry import _png_dimensions
from termseries.terminal.graphics import (
    _print_iterm2_png,
    _print_kitty_png,
    _print_sixel_png,
)
from termseries.terminal.panes.chart import PaneChart
from termseries.terminal.panes.session import DEFAULT_PANE, PaneOptions


def _write_png_file(path: str, png: bytes) -> None:
    """Write *png* to *path*, raising a clean RuntimeError on I/O failure."""
    try:
        with open(path, "wb") as f:
            f.write(png)
    except OSError as exc:
        raise RuntimeError(f"Could not write to {path}: {exc}") from exc


def _inline_protocol(probes: dict[str, bool] | None = None) -> str | None:
    """Use known terminal identifiers first, then ask an unidentified TTY."""
    if _is_kitty() or _is_ghostty():
        return "kitty"
    if _is_iterm2():
        return "iterm2"
    if _is_sixel_terminal():
        return "sixel"
    if probes is None:
        probes = detect_supported_image_protocols()
    return next((name for name in ("kitty", "iterm2", "sixel") if probes[name]), None)


def _output_png(
    png: bytes,
    series_names: list[str],
    ratio: tuple[int, int],
    period: str,
    *,
    copy: bool = False,
    output: str = "auto",
    protocol: str = "auto",
    pane: PaneOptions | None = DEFAULT_PANE,
    pane_chart: PaneChart | None = None,
    quiet: bool = False,
) -> str:
    """Handle output of rendered PNG: optional clipboard copy, inline display
    (Kitty TGP / iTerm2 / Sixel), named file write, or raw stdout.

    Parameters
    ----------
    output:
        "auto"   — inline if terminal supports it, else auto-named file (default)
        "pane"   — display in a dedicated split, saving only on failure
        "inline" — force inline; warn and fall back to file if no protocol detected
        "-"      — write raw PNG bytes to stdout (no terminal escapes)
        other    — write PNG to this path
    protocol:
        "auto"   — detect from terminal identity or a capability query (default)
        "kitty"  — Kitty Terminal Graphics Protocol
        "iterm2" — iTerm2 OSC 1337 Inline Images Protocol
        "sixel"  — Sixel graphics
    """
    import warnings

    if copy:
        _copy_to_clipboard(png)
        w, h = _png_dimensions(png)
        msg = f"Plot ({w}x{h}) copied to clipboard."
        if _is_docker():
            msg += " (Docker container -- may not reach your local clipboard)"
        elif _is_ssh_session():
            msg += " (remote machine -- may not reach your local clipboard)"
        if not quiet and output != "-":
            print(msg)

    # Raw stdout: binary PNG bytes, no terminal escapes
    if output == "-":
        sys.stdout.buffer.write(png)
        sys.stdout.buffer.flush()
        return "-"

    if output == "pane":
        from tempfile import NamedTemporaryFile

        from termseries.terminal.panes.session import present

        if pane is not None and present(png, pane, quiet, chart=pane_chart):
            return "pane"

        # Preserve the result only when delivery failed. Never replace an export.
        with NamedTemporaryFile(
            dir=".", prefix="termseries_", suffix=".png", delete=False
        ) as saved:
            saved.write(png)
        if not quiet:
            print(f"Wrote plot to {saved.name}")
        return saved.name

    # Named file
    if output not in ("auto", "inline"):
        _write_png_file(output, png)
        if not quiet:
            print(f"Wrote plot to {output}")
        return output

    # --- Inline / auto logic ---

    if sys.stdout.isatty():
        selected: str | None = protocol
        if protocol == "auto":
            selected = _inline_protocol()
        elif output == "auto" and _inline_protocol() is None:
            selected = None
        if selected is not None:
            writers: dict[str, Callable[[bytes], None]] = {
                "kitty": _print_kitty_png,
                "iterm2": _print_iterm2_png,
                "sixel": _print_sixel_png,
            }
            writers[selected](png)
            sys.stdout.flush()
            return "inline"

    if output == "inline":
        warnings.warn(
            "No inline protocol detected; falling back to file output.",
            stacklevel=2,
        )
    elif not quiet:
        print("No inline image protocol detected; saving plot to file.")

    # Auto-named file fallback
    out = auto_output_filename(series_names, period, ratio)
    _write_png_file(out, png)
    if not quiet:
        print(f"Wrote plot to {out}")
    return out
