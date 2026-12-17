"""Tests for termseries.terminal.geometry."""

import struct

from termseries.terminal.geometry import _png_dimensions

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class TestPngDimensions:
    def test_small_png(self, small_png: bytes) -> None:
        assert _png_dimensions(small_png) == (2, 3)

    def test_large_png(self, large_png: bytes) -> None:
        assert _png_dimensions(large_png) == (200, 200)

    def test_manual_ihdr(self) -> None:
        header = PNG_SIGNATURE + b"\x00\x00\x00\rIHDR"
        header += struct.pack(">II", 640, 480)
        header += b"\x08\x02\x00\x00\x00"
        assert _png_dimensions(header) == (640, 480)
