"""Run the MCP server for coding agents and other clients."""

from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path
from typing import Annotated

import typer


def mcp_command(
    root: Annotated[
        Path,
        typer.Option(
            help="Directory for series and charts", file_okay=False, show_default=True
        ),
    ] = Path(".termseries"),
) -> None:
    """Serve fetch, plot and compare to MCP clients on stdin and stdout."""
    if find_spec("mcp") is None:
        raise typer.BadParameter(
            "The MCP server needs an extra: pip install 'termseries[mcp]'"
        )
    from termseries.mcp_server import build_server

    build_server(root).run()
