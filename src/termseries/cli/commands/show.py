"""Display a previously exported chart without running its source."""

from io import BytesIO
from pathlib import Path
from typing import Annotated

import typer
from PIL import Image

from termseries.terminal.panes.session import present


def show(
    ctx: typer.Context,
    path: Annotated[Path, typer.Argument(exists=True, dir_okay=False, readable=True)],
) -> None:
    """Display an existing PNG in a reusable Rex, HERDR or iTerm2 split."""
    try:
        png = path.read_bytes()
        with Image.open(BytesIO(png), formats=["PNG"]) as image:
            image.verify()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise typer.BadParameter(f"Cannot read PNG {path}: {exc}") from exc
    params = ctx.find_root().params
    if not present(png, ctx.obj, params["quiet"]):
        raise typer.Exit(1)
