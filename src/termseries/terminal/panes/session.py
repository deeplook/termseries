"""Show a PNG in a dedicated local terminal split, keyed by its origin."""

from __future__ import annotations

import hashlib
import os
import socket
import stat
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

from termseries.terminal.environment import _is_ssh_session
from termseries.terminal.panes import herdr, iterm2, rex
from termseries.terminal.panes.chart import PaneChart
from termseries.terminal.panes.process import lineage


@dataclass(frozen=True, slots=True)
class PaneOptions:
    host: str = "auto"
    split: str = "below"
    percent: int = 50
    # Fit measurement and delivery must address the same new viewer.
    new: bool = False
    floating: bool = False
    transport: Callable[[str, str, bytes], bytes] | None = field(
        default=None, compare=False, repr=False
    )
    _instance: str = field(
        default_factory=lambda: uuid4().hex, compare=False, repr=False
    )

    def viewer_key(self, kind: str, origin: str) -> str:
        suffix = ":" + self._instance if self.new else ""
        return hashlib.sha256(f"{kind}:{origin}{suffix}".encode()).hexdigest()[:32]


DEFAULT_PANE = PaneOptions()


def _origin(pane: str) -> tuple[str, str]:
    if os.name != "posix" or _is_ssh_session():
        raise RuntimeError("Pane output requires a local Rex, HERDR or iTerm2 session.")
    candidates = [
        (kind, origin, processes)
        for kind, origin, processes in (
            ("rex", rex.current_block(), rex.processes),
            ("herdr", herdr.current_pane(), herdr.processes),
        )
        if origin and pane in ("auto", kind)
    ]
    if candidates:
        # Inherited IDs can belong to another project or an outer multiplexer.
        # Only a process in our own ancestry can establish the origin.
        ancestors = lineage()
        matches = []
        for kind, origin, processes in candidates:
            try:
                pids = processes(origin)
            except (OSError, RuntimeError):
                if len(candidates) == 1:
                    raise
                continue
            for index, pid in enumerate(ancestors):
                if pid in pids:
                    matches.append((index, kind, origin))
                    break
        if not matches or len({index for index, _, _ in matches}) != len(matches):
            raise RuntimeError(
                "Cannot verify the originating pane. Run from the intended terminal."
            )
        _, kind, origin = min(matches)
        return kind, origin
    session = os.environ.get("ITERM_SESSION_ID", "").split(":")[-1]
    if pane in ("auto", "iterm2") and session and sys.platform == "darwin":
        return "iterm2", session
    raise RuntimeError(f"No originating terminal pane found for {pane}.")


def _directory() -> Path:
    # A short path keeps AF_UNIX addresses below macOS's 104-byte limit.
    root = Path("/tmp") / f"termseries-{os.getuid()}"
    root.mkdir(mode=0o700, exist_ok=True)
    info = root.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise RuntimeError("Unsafe pane socket directory.")
    return root


def _launch(kind: str, origin: str, address: Path, pane: PaneOptions) -> None:
    viewer = [
        sys.executable,
        "-I",
        "-m",
        "termseries.terminal.panes.viewer",
        kind,
        str(address),
    ]
    if kind == "herdr":
        herdr.launch(origin, viewer, pane.split, pane.percent)
        return
    if kind == "rex":
        command = rex.split_command(origin, viewer, pane.split, pane.percent)
    else:
        command = iterm2.split_command(origin, viewer, pane.split, pane.percent)
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=15)
    except subprocess.TimeoutExpired as exc:
        hint = " Check macOS Automation permissions." if kind == "iterm2" else ""
        raise RuntimeError(f"Timed out opening {kind} split.{hint}") from exc
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"{kind} could not open a split.")


def _send(address: Path, payload: bytes) -> bytes | None:
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(5)
        try:
            client.connect(str(address))
        except (FileNotFoundError, ConnectionRefusedError):
            return None
        client.sendall(payload)
        client.shutdown(socket.SHUT_WR)
        with client.makefile("rb") as stream:
            reply = stream.read(64)
        if not reply:
            raise RuntimeError("Close the old chart pane and retry.")
        return reply


def _request(kind: str, origin: str, payload: bytes, pane: PaneOptions) -> bytes:
    """Start a viewer if needed and wait for its response."""
    import fcntl

    if pane.floating:
        if pane.transport is None:
            raise RuntimeError("Missing floating pane transport.")
        return pane.transport(kind, origin, payload)
    address = _directory() / pane.viewer_key(kind, origin)
    if pane.new:
        # Only this invocation knows the address. Once delivered, the viewer
        # can redraw on resize without leaving a socket or lock file behind.
        try:
            return _deliver(kind, origin, address, payload, pane)
        finally:
            if payload != b"size":
                address.unlink(missing_ok=True)
    # Serialize launches so simultaneous requests do not create duplicate panes.
    with address.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _deliver(kind, origin, address, payload, pane)


def _deliver(
    kind: str, origin: str, address: Path, payload: bytes, pane: PaneOptions
) -> bytes:
    if reply := _send(address, payload):
        return reply
    address.unlink(missing_ok=True)
    _launch(kind, origin, address, pane)
    return _wait_for_viewer(address, payload, kind)


def _wait_for_viewer(address: Path, payload: bytes, kind: str) -> bytes:
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if reply := _send(address, payload):
            return reply
        time.sleep(0.1)
    raise RuntimeError(f"Timed out waiting for the {kind} pane.")


def pane_size(pane: PaneOptions) -> tuple[int, int]:
    """Measure the destination after splitting, before rendering the chart."""
    reply = _request(*_origin(pane.host), b"size", pane)
    try:
        width, height = map(int, reply.split())
        if min(width, height) <= 0 or width * height > 100_000_000:
            raise ValueError
    except ValueError as exc:
        raise RuntimeError("Invalid pane dimensions.") from exc
    return width, height


def display(
    png: bytes, pane: PaneOptions = DEFAULT_PANE, *, chart: PaneChart | None = None
) -> str:
    kind, origin = _origin(pane.host)
    payload = b"chart:" + chart.encode() + b"\n" + png if chart else png
    if _request(kind, origin, payload, pane) != b"1":
        raise RuntimeError("The chart viewer did not confirm delivery.")
    return kind


def present(
    png: bytes, pane: PaneOptions, quiet: bool, *, chart: PaneChart | None = None
) -> bool:
    """Report display errors without discarding the saved chart."""
    try:
        kind = display(png, pane, chart=chart)
    except (OSError, RuntimeError) as exc:
        print(f"Could not display chart in pane: {exc}", file=sys.stderr)
        return False
    if not quiet:
        print(f"Sent chart to {kind} pane.")
    return True
