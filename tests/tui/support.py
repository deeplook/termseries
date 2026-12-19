"""Headless Textual app factories, sample images and Pilot wait helpers."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from io import BytesIO
from typing import Any
from unittest.mock import patch

from PIL import Image as PILImage

from termseries.tui import _build_app
from tests.conftest import make_series

_PERIOD_CHOICES = ["7d", "1mo", "3mo", "1y"]


def _make_png(width: int = 4, height: int = 3) -> bytes:
    """Create a minimal valid PNG via Pillow."""
    buf = BytesIO()
    PILImage.new("RGB", (width, height), color=(0, 128, 255)).save(buf, format="PNG")
    return buf.getvalue()


_SMALL_PNG = _make_png()


def _fake_fetch(columns: list[str], period: str) -> dict:  # type: ignore[type-arg]
    return {col: make_series() for col in columns}


def _make_app(**kwargs: Any) -> Any:
    """Build a non-Ghostty app with a mocked fetch_fn."""
    defaults: dict[str, Any] = {
        "initial_columns": ["TSLA"],
        "period_choices": _PERIOD_CHOICES,
        "period": "7d",
        "fetch_fn": _fake_fetch,
    }
    defaults.update(kwargs)
    with patch("termseries.tui._is_ghostty", return_value=False):
        return _build_app(**defaults)


async def _wait_for_screen_count(pilot: Any, count: int, tries: int = 100) -> None:
    """Poll until the app's screen_stack reaches *count* screens.

    A modal's dismiss() and its push_screen callback don't necessarily
    finish popping the screen within a fixed number of pilot.pause() calls
    -- how many event-loop ticks that takes varies with runner load, which
    is why a hardcoded pause count is flaky on a slower CI runner (observed
    on Windows). Poll instead of guessing, and raise instead of silently
    proceeding on a stack that never converged -- that used to surface as
    a confusing failure several lines later instead of here.
    """
    for _ in range(tries):
        if len(pilot.app.screen_stack) == count:
            return
        await pilot.pause()
        await asyncio.sleep(0.01)
    if pilot.app._exception is not None:
        raise pilot.app._exception
    raise AssertionError(
        f"screen_stack never reached {count} screens after {tries} tries: "
        f"{pilot.app.screen_stack!r}"
    )


async def _wait_until(condition: Callable[[], bool], tries: int = 300) -> None:
    """Poll for the result of a background fetch instead of guessing its time."""
    for _ in range(tries):
        if condition():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("The condition never became true.")


async def _wait_for_focus(pilot: Any, widget_id: str, tries: int = 100) -> None:
    """Wait for a newly mounted modal's deferred initial focus to settle."""
    for _ in range(tries):
        focused = pilot.app.focused
        if focused is not None and focused.id == widget_id:
            return
        await pilot.pause()
        await asyncio.sleep(0.01)
    if pilot.app._exception is not None:
        raise pilot.app._exception
    focused = pilot.app.focused
    raise AssertionError(
        f"focus never reached #{widget_id} after {tries} tries: {focused!r}"
    )
