"""HERDR split creation and caller verification."""

from __future__ import annotations

import os
import shlex

from termseries.terminal.panes.process import query, run


def current_pane() -> str | None:
    return os.environ.get("HERDR_PANE_ID")


def processes(pane: str) -> set[int]:
    reply = query(["herdr", "pane", "process-info", "--pane", pane])
    try:
        info = reply["result"]["process_info"]
        if info["pane_id"] != pane:
            return set()
        pids = [
            info.get("shell_pid"),
            *(p["pid"] for p in info.get("foreground_processes", [])),
        ]
    except (KeyError, TypeError, AttributeError) as exc:
        raise RuntimeError("Missing HERDR pane process information.") from exc
    return {pid for pid in pids if isinstance(pid, int) and pid > 1}


def launch(origin: str, viewer: list[str], direction: str, percent: int) -> None:
    if direction not in ("below", "right"):
        raise RuntimeError("HERDR supports --split below or right.")
    command = "exec " + shlex.join(viewer)
    if "\n" in command or "\r" in command:
        raise RuntimeError("Invalid viewer command.")
    # HERDR's ratio is the share retained by the original pane.
    reply = query(
        [
            "herdr",
            "pane",
            "split",
            "--pane",
            origin,
            "--direction",
            "down" if direction == "below" else "right",
            "--ratio",
            str((100 - percent) / 100),
            "--no-focus",
        ]
    )
    try:
        child = reply["result"]["pane"]["pane_id"]
    except (KeyError, TypeError) as exc:
        raise RuntimeError("HERDR did not return a new pane.") from exc
    if (
        not isinstance(child, str)
        or not child
        or child == origin
        or child.startswith("-")
    ):
        raise RuntimeError("Invalid HERDR split destination.")
    run(["herdr", "pane", "run", child, command])
