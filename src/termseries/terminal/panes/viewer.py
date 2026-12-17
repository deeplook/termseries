"""Child process for a termseries-owned split. Redraw fitted charts locally."""

from __future__ import annotations

import contextlib
import os
import shutil
import socket
import sys

from termseries.terminal.geometry import _png_dimensions, _terminal_pixels
from termseries.terminal.graphics import _print_iterm2_png, _print_kitty_png
from termseries.terminal.panes.chart import PaneChart


def _grid() -> os.terminal_size:
    # Ignore COLUMNS and LINES inherited from the launching shell.
    try:
        return os.get_terminal_size(sys.stdout.fileno())
    except OSError:
        return shutil.get_terminal_size()


def _pixels() -> tuple[int, int]:
    from textual_image._terminal import get_cell_size

    width, height = _terminal_pixels()
    if width and height:
        return width, height
    cell = get_cell_size()
    grid = _grid()
    return grid.columns * cell.width, grid.lines * cell.height


def serve(kind: str, address: str) -> None:
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(address)
        server.listen()
        server.settimeout(0.15)
        png = b""
        chart = None
        size = _grid(), _terminal_pixels()
        pending = False
        while True:
            try:
                connection, _ = server.accept()
            except TimeoutError:
                current = _grid(), _terminal_pixels()
                if current != size:
                    size = current
                    pending = True
                    continue
                # Wait until the grid settles, coalescing intermediate drag events.
                if png and pending:
                    pending = False
                    png = _present(kind, png, chart, size[0])
                continue
            with connection:
                connection.settimeout(5)
                try:
                    with connection.makefile("rb") as stream:
                        data = stream.read()
                    if data == b"size":
                        width, height = _pixels()
                        connection.sendall(f"{width} {height}".encode())
                        continue
                    next_chart = None
                    image = data
                    if data.startswith(b"chart:"):
                        payload, _, image = data[6:].partition(b"\n")
                        next_chart = PaneChart.decode(payload)
                    if len(image) >= 24 and image.startswith(b"\x89PNG\r\n\x1a\n"):
                        chart, png = next_chart, image
                        size = _grid(), _terminal_pixels()
                        pending = False
                        png = _present(kind, png, chart, size[0])
                        connection.sendall(b"1")
                except (
                    TimeoutError,
                    ConnectionError,
                    ValueError,
                    TypeError,
                    AttributeError,
                ):
                    continue


def _present(
    kind: str, png: bytes, chart: PaneChart | None, grid: os.terminal_size
) -> bytes:
    """Fit the first frame even if the split moved while the CLI rendered it."""
    if chart is not None:
        pixels = _pixels()
        if _png_dimensions(png) != pixels:
            try:
                png = chart.render(*pixels)
            except (OSError, ValueError, RuntimeError, ArithmeticError):
                # Keep the viewer alive without forcing a stale image into the grid.
                _draw(kind, png, None)
                return png
    _draw(kind, png, grid if chart is not None else None)
    return png


def _draw(kind: str, png: bytes, grid: os.terminal_size | None) -> None:
    sys.stdout.write("\033[2J\033[H")
    if kind in ("rex", "herdr"):
        _print_kitty_png(png, grid=grid)
    else:
        _print_iterm2_png(png, grid=grid)
    sys.stdout.flush()


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        serve(*sys.argv[1:])
