"""Tests for termseries.terminal.graphics."""

import base64

import pytest

from termseries.terminal.graphics import (
    _print_iterm2_png,
    _print_kitty_png,
    _print_sixel_png,
)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class TestPrintIterm2Png:
    def test_format(self, small_png: bytes, capsys: pytest.CaptureFixture[str]) -> None:
        _print_iterm2_png(small_png)
        out = capsys.readouterr().out
        assert out.startswith(
            "\033]1337;File=inline=1;width=100%;preserveAspectRatio=1:"
        )
        assert out.endswith("\a\n")
        b64_part = out[
            len("\033]1337;File=inline=1;width=100%;preserveAspectRatio=1:") : -2
        ]
        decoded = base64.b64decode(b64_part)
        assert decoded == small_png


class TestPrintKittyPng:
    def test_single_chunk(
        self, small_png: bytes, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A small PNG fits in one chunk: first (and only) chunk has m=0."""
        _print_kitty_png(small_png)
        out = capsys.readouterr().out
        # First chunk header: a=T,f=100,c=<cols>,m=0
        assert out.startswith("\033_Ga=T,f=100,c=")
        assert ",m=0;" in out
        assert out.endswith("\033\\\n")
        semi = out.index(";")
        payload = out[semi + 1 : -len("\033\\\n")]
        assert base64.b64decode(payload) == small_png

    def test_single_chunk_includes_cols(
        self, small_png: bytes, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """First chunk must include c=<N> where N is a positive integer."""
        _print_kitty_png(small_png)
        out = capsys.readouterr().out
        import re

        match = re.search(r"c=(\d+)", out)
        assert match is not None, "c= parameter missing from kitty sequence"
        assert int(match.group(1)) > 0

    def test_multi_chunk(
        self, large_png: bytes, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A large PNG produces multiple chunks with correct m= flags."""
        _print_kitty_png(large_png)
        out = capsys.readouterr().out

        chunks = out.split("\033_G")
        chunks = [c for c in chunks if c]

        assert len(chunks) >= 2, "Expected at least 2 chunks for a large PNG"

        first = chunks[0]
        assert first.startswith("a=T,f=100,c=")
        assert ",m=1;" in first

        for middle in chunks[1:-1]:
            assert middle.startswith("m=1;")

        last = chunks[-1]
        assert last.startswith("m=0;")

        assert out.endswith("\n")

    def test_chunk_payload_size(
        self, large_png: bytes, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Each chunk's base64 payload must be at most 4096 chars."""
        _print_kitty_png(large_png)
        out = capsys.readouterr().out

        chunks = [c for c in out.split("\033_G") if c]
        for chunk in chunks:
            semi = chunk.index(";")
            end = chunk.index("\033\\")
            payload = chunk[semi + 1 : end]
            assert len(payload) <= 4096

    def test_roundtrip(
        self, large_png: bytes, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Concatenating all chunk payloads and decoding gives back the PNG."""
        _print_kitty_png(large_png)
        out = capsys.readouterr().out

        chunks = [c for c in out.split("\033_G") if c]
        b64_all = ""
        for chunk in chunks:
            semi = chunk.index(";")
            end = chunk.index("\033\\")
            b64_all += chunk[semi + 1 : end]
        assert base64.b64decode(b64_all) == large_png


class TestPrintSixelPng:
    @pytest.mark.filterwarnings("ignore::DeprecationWarning:textual_image")  # type: ignore[misc]
    def test_dcs_framing(
        self, small_png: bytes, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Sixel output should start with DCS (ESC P) and end with ST (ESC \\)."""
        _print_sixel_png(small_png)
        out = capsys.readouterr().out
        assert "\x1bP" in out or "\x90" in out, "Sixel output should contain DCS"
        assert "\x1b\\" in out or "\x9c" in out, "Sixel output should contain ST"
