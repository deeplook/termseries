"""Tests for termseries.terminal.detect module."""

from __future__ import annotations

import sys
from unittest.mock import MagicMock, patch

import pytest

from termseries.terminal.detect import (
    _read_response,
    detect_supported_image_protocols,
    supports_iterm2_inline_images,
    supports_kitty_graphics,
    supports_sixel,
)

# ===================================================================
# _read_response
# ===================================================================


class TestReadResponse:
    def test_stdin_fileno_raises_returns_empty(self) -> None:
        """If stdin.fileno() raises, return b''."""
        with patch("sys.stdin") as mock_stdin:
            mock_stdin.fileno.side_effect = Exception("no fileno")
            assert _read_response(0.1) == b""

    def test_stdin_not_tty_returns_empty(self) -> None:
        """If stdin fd is not a tty, return b''."""
        with (
            patch("sys.stdin") as mock_stdin,
            patch("termseries.terminal.detect.os.isatty", return_value=False),
        ):
            mock_stdin.fileno.return_value = 0
            assert _read_response(0.1) == b""

    def test_no_termios_returns_empty(self) -> None:
        """On platforms without termios/tty (e.g. Windows), return b'' up front."""
        with (
            patch("termseries.terminal.detect.termios", None),
            patch("termseries.terminal.detect.tty", None),
        ):
            assert _read_response(0.1) == b""

    @pytest.mark.skipif(
        sys.platform == "win32", reason="mocks termios/tty, which don't exist here"
    )
    def test_tty_reads_data_until_quiet(self) -> None:
        """With a real tty, read data until stream goes quiet."""
        with (
            patch("sys.stdin") as mock_stdin,
            patch("termseries.terminal.detect.os.isatty", return_value=True),
            patch("termseries.terminal.detect.termios.tcgetattr", return_value=[]),
            patch("termseries.terminal.detect.tty.setcbreak"),
            patch("termseries.terminal.detect.termios.tcsetattr"),
            patch(
                "termseries.terminal.detect.select.select",
                side_effect=[
                    ([0], [], []),  # first call: data ready
                    ([], [], []),  # second call: quiet — break
                ],
            ),
            patch(
                "termseries.terminal.detect.os.read", return_value=b"\x1b_Gresp\x1b\\"
            ),
        ):
            mock_stdin.fileno.return_value = 0
            result = _read_response(0.5)
        assert result == b"\x1b_Gresp\x1b\\"

    @pytest.mark.skipif(
        sys.platform == "win32", reason="mocks termios/tty, which don't exist here"
    )
    def test_tty_empty_read_breaks(self) -> None:
        """An empty os.read() (EOF) breaks the loop."""
        with (
            patch("sys.stdin") as mock_stdin,
            patch("termseries.terminal.detect.os.isatty", return_value=True),
            patch("termseries.terminal.detect.termios.tcgetattr", return_value=[]),
            patch("termseries.terminal.detect.tty.setcbreak"),
            patch("termseries.terminal.detect.termios.tcsetattr"),
            patch(
                "termseries.terminal.detect.select.select", return_value=([0], [], [])
            ),
            patch("termseries.terminal.detect.os.read", return_value=b""),
        ):
            mock_stdin.fileno.return_value = 0
            result = _read_response(0.5)
        assert result == b""


# ===================================================================
# supports_iterm2_inline_images
# ===================================================================


class TestSupportsIterm2InlineImages:
    def _call(self, response: bytes) -> bool:
        mock_stdout = MagicMock()
        with (
            patch("sys.stdout", mock_stdout),
            patch("termseries.terminal.detect._read_response", return_value=response),
        ):
            return supports_iterm2_inline_images()

    def test_returns_true_when_capability_f_present(self) -> None:
        assert self._call(b"\x1b]1337;Capabilities=F\x1b\\") is True

    def test_returns_false_when_no_capabilities(self) -> None:
        assert self._call(b"") is False

    def test_returns_false_when_f_missing(self) -> None:
        assert self._call(b"Capabilities=XY") is False


# ===================================================================
# supports_kitty_graphics
# ===================================================================


class TestSupportsKittyGraphics:
    def _call(self, response: bytes) -> bool:
        mock_stdout = MagicMock()
        with (
            patch("sys.stdout", mock_stdout),
            patch("termseries.terminal.detect._read_response", return_value=response),
        ):
            return supports_kitty_graphics()

    def test_returns_true_when_apc_in_response(self) -> None:
        assert self._call(b"\x1b_Gi=31;OK\x1b\\") is True

    def test_returns_false_when_no_apc(self) -> None:
        assert self._call(b"\x1b[?64;1;2c") is False

    def test_returns_false_when_empty(self) -> None:
        assert self._call(b"") is False


# ===================================================================
# supports_sixel
# ===================================================================


class TestSupportsSixel:
    def _call(self, response: bytes) -> bool:
        mock_stdout = MagicMock()
        with (
            patch("sys.stdout", mock_stdout),
            patch("termseries.terminal.detect._read_response", return_value=response),
        ):
            return supports_sixel()

    def test_returns_true_when_param_4_present(self) -> None:
        # DA response: ESC [ ? 64 ; 1 ; 4 ; 22 c
        assert self._call(b"\x1b[?64;1;4;22c") is True

    def test_returns_false_when_param_4_absent(self) -> None:
        assert self._call(b"\x1b[?64;1;22c") is False

    def test_returns_false_when_no_bracket(self) -> None:
        assert self._call(b"no bracket here") is False

    def test_returns_false_when_empty(self) -> None:
        assert self._call(b"") is False

    def test_handles_question_mark_prefix(self) -> None:
        """The '?' in DA responses is treated as a ';' separator."""
        assert self._call(b"\x1b[?4c") is True


# ===================================================================
# detect_supported_image_protocols
# ===================================================================


class TestDetectSupportedImageProtocols:
    def test_returns_dict_with_all_keys(self) -> None:
        with patch(
            "termseries.terminal.detect._read_response",
            return_value=b"\x1b_Gi=31;OK\x1b\\\x1b[?64;1;22c",
        ) as read:
            result = detect_supported_image_protocols()
        assert result == {"iterm2": False, "kitty": True, "sixel": False}
        read.assert_called_once()

    def test_multiple_replies_are_parsed_independently(self) -> None:
        reply = b"\x1b]1337;Capabilities=F\x07\x1b_Gi=31;EINVAL\x1b\\\x1b[?64;4c"
        with patch("termseries.terminal.detect._read_response", return_value=reply):
            assert detect_supported_image_protocols() == {
                "iterm2": True,
                "kitty": False,
                "sixel": True,
            }

    def test_redirected_stdout_receives_no_queries(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert not any(detect_supported_image_protocols().values())
        assert capsys.readouterr().out == ""


@pytest.mark.skipif(sys.platform == "win32", reason="requires termios")
@pytest.mark.parametrize("pending", [True, False])
def test_query_waits_for_cbreak_and_preserves_pending_input(pending: bool) -> None:
    import os

    from termseries.terminal import detect

    events = []
    with (
        patch("sys.stdin") as stdin,
        patch("sys.stdout") as stdout,
        patch("termseries.terminal.detect.os.isatty", return_value=True),
        patch("termseries.terminal.detect.os.ttyname", return_value="/dev/tty1"),
        patch("termseries.terminal.detect.os.tcgetpgrp", return_value=os.getpgrp()),
        patch("termseries.terminal.detect.termios.tcgetattr", return_value=[]),
        patch(
            "termseries.terminal.detect.tty.setcbreak",
            side_effect=lambda *_: events.append("ready"),
        ),
        patch(
            "termseries.terminal.detect.termios.tcsetattr",
            side_effect=lambda *_: events.append("restore"),
        ),
        patch(
            "termseries.terminal.detect.select.select",
            side_effect=[([0] if pending else [], [], []), ([0], [], []), ([], [], [])],
        ),
        patch(
            "termseries.terminal.detect.os.read", return_value=b"\x1b_Gi=31;OK\x1b\\"
        ) as read,
    ):
        stdin.fileno.return_value = 0
        stdout.buffer.write.side_effect = lambda _: events.append("query")
        supported = detect.detect_supported_image_protocols()
    assert supported["kitty"] is not pending
    if pending:
        assert events == ["ready", "restore"]
        read.assert_not_called()
    else:
        assert events == ["ready", "query", "restore"]


def test_probes_write_nothing_without_terminal_support():
    with (
        patch("termseries.terminal.detect.termios", None),
        patch("termseries.terminal.detect.tty", None),
        patch("sys.stdout") as stdout,
    ):
        assert not supports_iterm2_inline_images()
        assert not supports_kitty_graphics()
        assert not supports_sixel()
        assert not any(detect_supported_image_protocols().values())
        stdout.buffer.write.assert_not_called()
        stdout.flush.assert_not_called()
