"""Ghostty image widget and persistent terminal graphics."""

from __future__ import annotations

import base64
from io import BytesIO
from typing import Any

from PIL import Image as PILImage
from textual.geometry import Region
from textual.strip import Strip
from textual.widget import Widget


class GhosttyImage(Widget):
    """Placeholder widget for Ghostty inline image rendering.

    The actual image is sent out-of-band by TermSeriesApp._img_cycle()
    via driver.write() after every Textual render cycle.
    """

    can_focus = False

    def __init__(
        self,
        image: PILImage.Image | None = None,
        *,
        name: str | None = None,
        id: str | None = None,
        classes: str | None = None,
        disabled: bool = False,
    ) -> None:
        super().__init__(name=name, id=id, classes=classes, disabled=disabled)
        self._pil_image: PILImage.Image | None = None
        self.png_bytes: bytes | None = None
        self._image_version: int = 0
        if image is not None:
            self.image = image

    @property
    def image(self) -> PILImage.Image | None:
        return self._pil_image

    @image.setter
    def image(self, value: PILImage.Image | None) -> None:
        self._pil_image = value
        self.png_bytes = None
        if value is not None:
            buf = BytesIO()
            value.save(buf, format="PNG")
            self.png_bytes = buf.getvalue()
        self._image_version += 1
        self.refresh()

    def render_lines(self, crop: Region) -> list[Strip]:
        return [Strip([])] * crop.height

    _drawn_version: int | None = None

    def draw_overlay(self, driver: Any, overlay_active: bool) -> None:
        """Hide persistent graphics under dialogs and repaint on updates."""
        if overlay_active or self.png_bytes is None:
            if self._drawn_version is not None:
                driver.write("\x1b_Ga=d,d=a\x1b\\")
                driver.flush()
                self._drawn_version = None
            return
        if self._drawn_version == self._image_version:
            return

        r = self.region
        # Position cursor at chart top-left, then send TGP image.
        driver.write(f"\x1b7\x1b[{r.y + 1};{r.x + 1}H")
        b64 = base64.b64encode(self.png_bytes).decode("ascii")
        first = True
        while b64:
            chunk, b64 = b64[:4096], b64[4096:]
            m = 1 if b64 else 0
            if first:
                driver.write(f"\x1b_Ga=T,f=100,m={m};{chunk}\x1b\\")
                first = False
            else:
                driver.write(f"\x1b_Gm={m};{chunk}\x1b\\")
        driver.write("\x1b8")
        driver.flush()
        self._drawn_version = self._image_version
