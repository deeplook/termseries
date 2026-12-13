"""Debug logging shared by option parsing and execution."""

from __future__ import annotations

import typer


def _debug_echo(msg: str) -> None:
    """Print a debug line to stderr when the DEBUG env var is set."""
    import os

    if os.environ.get("DEBUG"):
        typer.echo(f"[debug] {msg}", err=True)
