"""Open a viewer split in the iTerm2 session a chart came from."""

from __future__ import annotations

import shlex

_ITERM = """
on run argv
    set origin to item 1 of argv
    set viewer to item 2 of argv
    tell application id "com.googlecode.iterm2"
        repeat with win in windows
            repeat with t in tabs of win
                repeat with s in sessions of t
                    if unique ID of s is origin then
                        tell s to split horizontally with default profile command viewer
                        return
                    end if
                end repeat
            end repeat
        end repeat
    end tell
    error "Originating iTerm2 session not found"
end run
"""


def split_command(
    origin: str, viewer: list[str], split: str, percent: int
) -> list[str]:
    """The osascript command that splits iTerm2 session *origin* around *viewer*."""
    if split not in ("below", "right") or percent != 50:
        raise RuntimeError("iTerm2 supports below or right at 50% only.")
    script = (
        _ITERM
        if split == "below"
        else _ITERM.replace("split horizontally", "split vertically")
    )
    return ["/usr/bin/osascript", "-e", script, "--", origin, shlex.join(viewer)]
