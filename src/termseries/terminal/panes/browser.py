"""Show HTML charts in a terminal-browser split beside the caller.

terminal-browser is a separate program that draws Chromium with the Kitty
graphics protocol. Only its documented commands are used, all of them here.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

from termseries.terminal.environment import _is_ssh_session
from termseries.terminal.panes import rex
from termseries.terminal.panes import session as panes
from termseries.terminal.panes.session import PaneOptions

COMMAND = "terminal-browser"
HOMEPAGE = "https://github.com/zenbu-labs/terminal-browser"
MISSING = f"HTML charts in a pane need {COMMAND}. See {HOMEPAGE}."
#: Starting Chromium takes longer than asking a multiplexer for a split.
_TIMEOUT = 30
_KEPT_PAGES = 20
_DIRECTIONS = {"below": "down", "above": "up", "left": "left", "right": "right"}


def available() -> bool:
    return shutil.which(COMMAND) is not None


def _run(*args: str) -> str:
    executable = shutil.which(COMMAND)
    if executable is None:
        raise RuntimeError(MISSING)
    try:
        result = subprocess.run(
            [executable, *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=_TIMEOUT,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"Timed out calling {COMMAND}.") from exc
    if result.returncode:
        message = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(message or f"{COMMAND} failed.")
    return result.stdout


def _cache() -> Path:
    """Charts can hold private observations, so only the user may read them."""
    directory = Path.home() / ".cache" / "termseries" / "html"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return directory


def save_page(html: str, filename: str) -> Path:
    """Keep the page where the browser can load it, and drop the oldest ones."""
    directory = _cache()
    path = directory / f"{uuid4().hex[:8]}_{filename}"
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with open(descriptor, "w", encoding="utf-8") as stream:
        stream.write(html)

    def age(page: Path) -> float:
        try:
            return page.stat().st_mtime
        except OSError:
            return 0

    pages = sorted(directory.glob("*.html"), key=age, reverse=True)
    for old in pages[_KEPT_PAGES:]:
        if old != path:
            with contextlib.suppress(OSError):
                old.unlink()
    return path


def _origin(host: str) -> tuple[str, str]:
    """Identify the caller's pane, refusing IDs inherited from another one.

    terminal-browser trusts the same environment variables, so a stale one
    would put the chart into somebody else's window.
    """
    if os.name != "posix" or _is_ssh_session():
        raise RuntimeError("HTML charts in a pane require a local terminal.")
    if host != "auto" or os.environ.get("REX_BLOCK") or os.environ.get("HERDR_PANE_ID"):
        return panes._origin(host)
    return "terminal", ""


def _page(url: str) -> str:
    """The URL without the state that the viewer keeps in its query."""
    return re.split(r"[?#]", url, maxsplit=1)[0]


def _browsers() -> list[dict[str, Any]]:
    try:
        found = json.loads(_run("ls", "--json"))["browsers"]
        return [item for item in found if item["inCurrentTab"]]
    except (ValueError, KeyError, TypeError) as exc:
        raise RuntimeError(f"Unexpected reply from {COMMAND} ls.") from exc


def _reuse(state: Path, url: str) -> bool:
    """Navigate the chart pane opened before, if it still shows that chart."""
    try:
        record = json.loads(state.read_text(encoding="utf-8"))
        key, page = record["browser"], record["page"]
        tab = next(
            tab["id"]
            for browser in _browsers()
            if browser["key"] == key
            for tab in browser["tabs"]
            if _page(tab["url"]) == page
        )
        action = ["action", "--browser", key, "--tab", str(tab)]
        _run(*action, "--follow", "--", "eval", f"location.href = {json.dumps(url)}")
    except (OSError, ValueError, KeyError, TypeError, StopIteration, RuntimeError):
        return False
    with contextlib.suppress(RuntimeError):
        _run("action", "--browser", key, "done")
    return True


@contextlib.contextmanager
def _keep_focus(kind: str, block: str) -> Iterator[None]:
    """Give Rex's focus back: terminal-browser moves it to the new split."""
    before = None
    if kind == "rex":
        with contextlib.suppress(OSError, RuntimeError):
            before = rex.focused(block)
    yield
    if before is not None:
        with contextlib.suppress(OSError, RuntimeError):
            if rex.focused(block) != before:
                rex.focus(block, before)


def open_page(url: str, pane: PaneOptions) -> None:
    """Show *url* in the caller's chart pane, splitting the terminal if needed."""
    if not available():
        raise RuntimeError(MISSING)
    origin = _origin(pane.host)
    name = hashlib.sha256(":".join(origin).encode()).hexdigest()[:32]
    state = _cache() / f"{name}.json"
    if pane.new or not _reuse(state, url):
        # terminal-browser accepts 0.2 to 0.95.
        size = min(0.95, max(0.2, pane.percent / 100))
        split = ["--split", _DIRECTIONS[pane.split], "--size", f"{size:g}"]
        with _keep_focus(*origin):
            reply = _run("open", url, *split)
        opened = re.search(r"opened (\S+)", reply)
        if opened is None or pane.new:
            return
        key = opened[1]
    else:
        key = json.loads(state.read_text(encoding="utf-8"))["browser"]
    record = {"browser": key, "page": _page(url)}
    state.write_text(json.dumps(record), encoding="utf-8")


def present(url: str, pane: PaneOptions, quiet: bool) -> bool:
    """Report display errors without discarding the saved chart."""
    try:
        open_page(url, pane)
    except (OSError, RuntimeError) as exc:
        print(f"Could not display chart in pane: {exc}", file=sys.stderr)
        return False
    if not quiet:
        print(f"Sent chart to a {COMMAND} pane.", flush=True)
    return True
