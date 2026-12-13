"""Probe terminal graphics protocols on a foreground Unix terminal.

The terminal must be ready to read replies before the query is written.
Skip probes on redirected streams and platforms without termios.
"""

import os
import re
import select
import sys
import time

try:
    import termios
    import tty
except ImportError:  # Windows has neither module
    termios = None  # type: ignore[assignment]
    tty = None  # type: ignore[assignment]


def _read_response(timeout: float = 0.5, *, query: bytes = b"") -> bytes:
    """Read terminal response in cbreak mode until data stops arriving or timeout."""
    if termios is None or tty is None:
        return b""
    try:
        fd = sys.stdin.fileno()
    except Exception:
        return b""
    if not os.isatty(fd):
        return b""
    try:
        if query and (
            not sys.stdout.isatty()
            or os.ttyname(fd) != os.ttyname(sys.stdout.fileno())
            or os.tcgetpgrp(fd) != os.getpgrp()
        ):
            return b""
        old_settings = termios.tcgetattr(fd)
    except (OSError, ValueError, termios.error):
        return b""
    response = b""
    try:
        tty.setcbreak(fd, termios.TCSANOW)
        # Do not flush queued keystrokes or compete with pending input.
        if query and select.select([fd], [], [], 0)[0]:
            return b""
        if query:
            sys.stdout.buffer.write(query)
            sys.stdout.flush()
        end_time = time.monotonic() + timeout
        while time.monotonic() < end_time:
            remaining = max(0.0, min(0.05, end_time - time.monotonic()))
            ready, _, _ = select.select([fd], [], [], remaining)
            if ready:
                chunk = os.read(fd, 1024)
                if not chunk:
                    break
                response += chunk
            elif response:  # Data received and stream has quieted
                break
    except (OSError, ValueError, termios.error):
        return b""
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
    return response


_ITERM = b"\x1b]1337;Capabilities\x1b\\"
_KITTY = b"\x1b_Gi=31,s=1,v=1,a=q,t=d,f=24;AAAA\x1b\\"
_ATTRIBUTES = b"\x1b[c"


def _protocols(response: bytes) -> dict[str, bool]:
    """Match complete replies, including the ID of our Kitty query."""
    return {
        "kitty": b"\x1b_Gi=31;OK\x1b\\" in response,
        "iterm2": bool(
            re.search(
                rb"\x1b\]1337;Capabilities=[^\x1b\x07]*F[^\x1b\x07]*(?:\x07|\x1b\\)",
                response,
            )
        ),
        "sixel": any(
            b"4" in params.split(b";")
            for params in re.findall(rb"\x1b\[\?([0-9;]+)c", response)
        ),
    }


def supports_iterm2_inline_images() -> bool:
    """Check for iTerm2 file support."""
    return _protocols(_read_response(0.3, query=_ITERM))["iterm2"]


def supports_kitty_graphics() -> bool:
    """Check for a positive Kitty graphics acknowledgement."""
    return _protocols(_read_response(query=_KITTY + _ATTRIBUTES))["kitty"]


def supports_sixel() -> bool:
    """Check for Sixel in the primary device attributes."""
    return _protocols(_read_response(0.3, query=_ATTRIBUTES))["sixel"]


def detect_supported_image_protocols() -> dict[str, bool]:
    """Query all three protocols in one bounded round trip."""
    return _protocols(_read_response(0.3, query=_ITERM + _KITTY + _ATTRIBUTES))
