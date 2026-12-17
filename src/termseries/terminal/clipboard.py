"""Copy a PNG to the system clipboard."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile


def _copy_to_clipboard(png_bytes: bytes) -> None:
    """Copy PNG image bytes to the system clipboard.

    Uses platform-specific commands via subprocess.
    """
    if sys.platform == "darwin":
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            f.write(png_bytes)
            tmp = f.name
        try:
            subprocess.run(
                [
                    "osascript",
                    "-e",
                    "set the clipboard to "
                    f'(read (POSIX file "{tmp}") as \u00abclass PNGf\u00bb)',
                ],
                check=True,
                stdout=subprocess.DEVNULL,
            )
        finally:
            os.unlink(tmp)
    elif sys.platform == "win32":
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            f.write(png_bytes)
            tmp = f.name
        try:
            ps_script = (
                "Add-Type -Assembly System.Windows.Forms;"
                "[System.Windows.Forms.Clipboard]::SetImage("
                f"[System.Drawing.Image]::FromFile('{tmp}'))"
            )
            subprocess.run(["powershell", "-Command", ps_script], check=True)
        finally:
            os.unlink(tmp)
    elif os.environ.get("WAYLAND_DISPLAY"):
        subprocess.run(
            ["wl-copy", "--type", "image/png"],
            input=png_bytes,
            check=True,
        )
    else:
        subprocess.run(
            ["xclip", "-selection", "clipboard", "-t", "image/png"],
            input=png_bytes,
            check=True,
        )
