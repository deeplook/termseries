"""Naming rules shared by the PNG and HTML outputs."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from typing import Literal

_FILENAME_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def auto_output_filename(
    series_names: Sequence[str],
    period: str,
    ratio: tuple[int, int],
    *,
    extension: Literal["png", "html"] = "png",
) -> str:
    """Build a readable auto-output filename that stays within path limits."""
    names = [
        _FILENAME_UNSAFE.sub("_", n.strip().upper()) for n in series_names if n.strip()
    ]
    names_part = "-".join(names[:6])
    if len(names) > 6:
        names_part += f"-plus{len(names) - 6}"
    if len(names_part) > 120:
        digest = hashlib.sha1(names_part.encode("utf-8")).hexdigest()[:10]
        names_part = f"{names_part[:96].rstrip('-')}-h{digest}"
    w, h = ratio
    return f"termseries_{names_part}_{period}_{w}x{h}.{extension}"
