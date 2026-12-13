"""Ghostty overlay lifecycle."""

from __future__ import annotations

from io import BytesIO

from PIL import Image as PILImage

from tests.tui.support import (
    _SMALL_PNG,
)


def test_ghostty_overlay_lifecycle() -> None:
    from unittest.mock import Mock

    from termseries.tui.ghostty import GhosttyImage

    driver = Mock()
    image = GhosttyImage(PILImage.open(BytesIO(_SMALL_PNG)))
    image.draw_overlay(driver, False)
    assert driver.flush.call_count == 1
    image.draw_overlay(driver, False)
    assert driver.flush.call_count == 1
    image.draw_overlay(driver, True)
    driver.write.assert_called_with("\x1b_Ga=d,d=a\x1b\\")
    image.draw_overlay(driver, False)
    assert driver.flush.call_count == 3
