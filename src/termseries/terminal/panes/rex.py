"""Rex session detection and terminal split commands."""

from __future__ import annotations

import os
import shutil

from termseries.terminal.panes.process import query, run

_BUNDLED_CLI = (
    "/Applications/Rex.app/Contents/Helpers/Rex Server.rex/Contents/MacOS/rex"
)


def executable() -> str:
    return shutil.which("rex") or _BUNDLED_CLI


def current_block() -> str | None:
    return os.environ.get("REX_BLOCK")


def processes(block: str) -> set[int]:
    reply = query(
        [
            executable(),
            "block",
            "call",
            "process",
            "--autostart=false",
            "-s",
            block,
            "-b",
            block,
        ]
    )
    return {
        proc["pid"]
        for key in ("child", "foreground")
        if isinstance(proc := reply.get(key), dict) and isinstance(proc.get("pid"), int)
    }


def split_command(
    block: str, viewer: list[str], direction: str, percent: int
) -> list[str]:
    """Anchor explicitly and keep focus on the caller."""
    return [
        executable(),
        "split",
        "--autostart=false",
        "-s",
        block,
        "-b",
        block,
        "--split",
        direction,
        "--ratio",
        str(percent),
        "--focus=false",
        "--label",
        "Termseries",
        "--shell=none",
        "--",
        *viewer,
    ]


def focused(block: str) -> str | None:
    """The focused block of the window that contains *block*."""
    view = query(
        [executable(), "api", "call", "--autostart=false", "-s", block, "session.view"]
    )
    for window in view.get("windows", []):
        layers = window.get("layers", [])
        if any(
            item.get("block_id") == block
            for layer in layers
            for item in layer.get("blocks", [])
        ):
            target = window.get("focused_block_id")
            return target if isinstance(target, str) else None
    return None


def focus(block: str, target: str) -> None:
    run([executable(), "focus", "--autostart=false", "-s", block, target])
