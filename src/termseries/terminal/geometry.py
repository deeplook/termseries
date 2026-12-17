"""Image and terminal sizes."""

from __future__ import annotations

import struct
import sys


def _png_dimensions(png_bytes: bytes) -> tuple[int, int]:
    """Read width and height from a PNG's IHDR chunk."""
    w, h = struct.unpack(">II", png_bytes[16:24])
    return w, h


def _terminal_pixels() -> tuple[int, int]:
    """Read the current terminal pixel bounds, with zero for unknown dimensions."""
    try:
        import fcntl
        import termios

        result = fcntl.ioctl(sys.stdout.fileno(), termios.TIOCGWINSZ, b"\x00" * 8)
        _, _, width, height = struct.unpack("HHHH", result)
        return width, height
    except (ImportError, OSError, AttributeError, ValueError):
        return 0, 0


def _terminal_pixel_width() -> int | None:
    return _terminal_pixels()[0] or None
