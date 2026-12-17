"""Print PNG images inline with the Kitty, Sixel and iTerm2 protocols."""

from __future__ import annotations

import base64
import sys
from io import BytesIO


def _print_kitty_png(png_bytes: bytes, *, grid: tuple[int, int] | None = None) -> None:
    """Print a PNG inline using Kitty's Terminal Graphics Protocol."""
    import shutil

    placement = (
        f"c={grid[0]},r={grid[1]},C=1"
        if grid
        else f"c={shutil.get_terminal_size().columns}"
    )
    b64 = base64.b64encode(png_bytes).decode("ascii")
    first = True
    while b64:
        chunk, b64 = b64[:4096], b64[4096:]
        m = 1 if b64 else 0
        if first:
            sys.stdout.write(f"\033_Ga=T,f=100,{placement},m={m};{chunk}\033\\")
            first = False
        else:
            sys.stdout.write(f"\033_Gm={m};{chunk}\033\\")
    if not grid:
        sys.stdout.write("\n")


def _print_sixel_png(png_bytes: bytes) -> None:
    """Print a PNG inline as Sixel graphics."""
    from PIL import Image as PILImage

    # Import the encoder directly. The renderable package probes the TTY again.
    from textual_image._sixel import image_to_sixels

    img = PILImage.open(BytesIO(png_bytes))
    sys.stdout.write(image_to_sixels(img))
    sys.stdout.write("\n")


def _print_iterm2_png(png_bytes: bytes, *, grid: tuple[int, int] | None = None) -> None:
    """Print a PNG to iTerm2 using the Inline Images Protocol.

    Uses width=100% to fill all available horizontal space.
    """
    b64 = base64.b64encode(png_bytes).decode("ascii")
    placement = (
        f"width={grid[0]};height={grid[1]};preserveAspectRatio=0"
        if grid
        else "width=100%;preserveAspectRatio=1"
    )
    sys.stdout.write(f"\033]1337;File=inline=1;{placement}:")
    sys.stdout.write(b64)
    sys.stdout.write("\a" if grid else "\a\n")
