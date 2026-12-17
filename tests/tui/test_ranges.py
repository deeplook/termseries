"""Period options, date range dialog and initial bounds."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any
from unittest.mock import patch

from textual.widgets import Input, Select

from termseries.timeseries.periods import parse_period, past_window_bounds
from termseries.tui.app import _CUSTOM, _FROM_TO
from tests.conftest import make_series
from tests.tui.support import (
    _SMALL_PNG,
    _make_app,
    _wait_for_focus,
    _wait_for_screen_count,
)


def _tracking_app(calls: list[str], **kwargs: Any) -> Any:
    """Build an app whose fetch records the period it was called with."""

    def tracking_fetch(cols: list[str], period: str) -> dict:  # type: ignore[type-arg]
        calls.append(period)
        return {c: make_series() for c in cols}

    return _make_app(fetch_fn=tracking_fetch, **kwargs)


class TestPeriodSelect:
    async def test_selecting_period_triggers_fetch_with_new_period(self) -> None:
        """Choosing a concrete period from the dropdown re-fetches with it."""
        calls: list[str] = []
        with patch("termseries.tui._render_png", return_value=_SMALL_PNG):
            async with _tracking_app(calls).run_test() as pilot:
                await pilot.pause()
                pilot.app.query(Select)[0].value = "1mo"
                await pilot.pause()
        assert "1mo" in calls

    async def test_custom_option_reveals_custom_input(self) -> None:
        """Picking the 'custom…' sentinel reveals the free-form period input."""
        with patch("termseries.tui._render_png", return_value=_SMALL_PNG):
            async with _make_app().run_test() as pilot:
                await pilot.pause()
                pilot.app.query(Select)[0].value = _CUSTOM
                await pilot.pause()
                assert pilot.app.query_one("#custom-period", Input).display is True

    async def test_valid_custom_period_is_added_and_fetched(self) -> None:
        """A valid custom period is accepted, added to the dropdown, and fetched."""
        calls: list[str] = []
        with patch("termseries.tui._render_png", return_value=_SMALL_PNG):
            async with _tracking_app(calls).run_test() as pilot:
                await pilot.pause()
                pilot.app.query(Select)[0].value = _CUSTOM
                await pilot.pause()
                custom = pilot.app.query_one("#custom-period", Input)
                custom.focus()
                custom.value = "14d"
                await pilot.press("enter")
                await pilot.pause()
                option_values = {v for _, v in pilot.app.query(Select)[0]._options}
        assert "14d" in calls
        assert "14d" in option_values

    async def test_invalid_custom_period_warns_and_reverts(self) -> None:
        """An unparseable custom period is rejected and never fetched."""
        calls: list[str] = []
        with patch("termseries.tui._render_png", return_value=_SMALL_PNG):
            async with _tracking_app(calls).run_test() as pilot:
                await pilot.pause()
                pilot.app.query(Select)[0].value = _CUSTOM
                await pilot.pause()
                custom = pilot.app.query_one("#custom-period", Input)
                custom.focus()
                custom.value = "not-a-period"
                await pilot.press("enter")
                await pilot.pause()
                assert pilot.app.is_running
                assert custom.display is False
        assert "not-a-period" not in calls

    async def test_escape_cancels_custom_input(self) -> None:
        """Escape while editing a custom period hides the input without fetching."""
        with patch("termseries.tui._render_png", return_value=_SMALL_PNG):
            async with _make_app().run_test() as pilot:
                await pilot.pause()
                pilot.app.query(Select)[0].value = _CUSTOM
                await pilot.pause()
                pilot.app.query_one("#custom-period", Input).focus()
                await pilot.press("escape")
                await pilot.pause()
                assert pilot.app.query_one("#custom-period", Input).display is False


class TestPeriodSelectWidth:
    async def test_custom_and_from_to_labels_do_not_wrap_in_overlay(self) -> None:
        """The full period list is long enough to scroll the overlay; the
        scrollbar eats extra width, so 'custom…'/'from-to…' need a wider
        buffer than the non-scrolling dropdowns or they wrap mid-word."""
        import re

        from textual.widgets._select import SelectOverlay

        from termseries.timeseries.periods import TUI_PERIOD_CHOICES

        with patch("termseries.tui._render_png", return_value=_SMALL_PNG):
            async with _make_app(period_choices=TUI_PERIOD_CHOICES).run_test(
                size=(60, 20)
            ) as pilot:
                await pilot.pause()
                s1 = pilot.app.query(Select)[0]
                s1.focus()
                await pilot.press("enter")
                overlay = s1.query_one(SelectOverlay)
                overlay.action_last()
                await pilot.pause()
                svg = pilot.app.export_screenshot()
                texts = {
                    t.strip() for t in re.findall(r">([^<]+)</text>", svg) if t.strip()
                }
        assert "custom…" in texts
        assert "from-to…" in texts


class TestFromToSelect:
    async def test_selecting_from_to_opens_modal(self) -> None:
        """Picking the 'from-to…' sentinel pushes the modal dialog."""
        with patch("termseries.tui._render_png", return_value=_SMALL_PNG):
            async with _make_app().run_test() as pilot:
                await pilot.pause()
                assert len(pilot.app.screen_stack) == 1
                pilot.app.query(Select)[0].value = _FROM_TO
                await pilot.pause()
                assert len(pilot.app.screen_stack) == 2
                assert pilot.app.screen.query_one("#from-input", Input)
                assert pilot.app.screen.query_one("#to-input", Input)

    async def test_escape_cancels_from_to_modal(self) -> None:
        """Escape on the modal dismisses it without changing the period."""
        with patch("termseries.tui._render_png", return_value=_SMALL_PNG):
            async with _make_app().run_test() as pilot:
                await pilot.pause()
                pilot.app.query(Select)[0].value = "1mo"
                await pilot.pause()
                pilot.app.query(Select)[0].value = _FROM_TO
                await pilot.pause()
                await pilot.press("escape")
                await pilot.pause()
                assert len(pilot.app.screen_stack) == 1
                assert pilot.app.query(Select)[0].value == "1mo"

    async def test_valid_from_to_range_is_added_and_filters_data(self) -> None:
        """Submitting from/to dates filters fetched data to that window."""
        data = {
            "TSLA": [
                (datetime(2024, 1, 1, tzinfo=timezone.utc), 1.0),
                (datetime(2024, 5, 15, tzinfo=timezone.utc), 2.0),
                (datetime(2024, 12, 1, tzinfo=timezone.utc), 3.0),
            ]
        }
        captured: dict[str, object] = {}
        fetched_periods: list[str] = []

        def fetch(cols: list[str], period: str) -> dict:  # type: ignore[type-arg]
            fetched_periods.append(period)
            captured["fetch_period"] = period
            return {c: list(data["TSLA"]) for c in cols}

        def render(series: object, *args: object, **kwargs: object) -> bytes:
            captured["series"] = series
            captured["xlim"] = kwargs["xlim"]
            return _SMALL_PNG

        with patch("termseries.tui._render_png", side_effect=render):
            async with _make_app(fetch_fn=fetch).run_test() as pilot:
                await pilot.pause()
                pilot.app.query(Select)[0].value = _FROM_TO
                await pilot.pause()
                pilot.app.screen.query_one("#from-input", Input).value = "2024-05"
                pilot.app.screen.query_one("#to-input", Input).value = "2024-06"
                await _wait_for_focus(pilot, "from-input")
                # Enter advances through the dialog without relying on mouse
                # coordinates, which may be outside Windows CI's small viewport.
                await pilot.press("enter")
                await pilot.pause()
                await _wait_for_focus(pilot, "to-input")
                await pilot.press("enter")
                await _wait_for_screen_count(pilot, 1)
                option_values = {v for _, v in pilot.app.query(Select)[0]._options}

        # The Input.Submitted event must not bubble out of the modal and
        # reach the app while the Period select still holds the raw
        # "__from_to__" sentinel -- that would pass the sentinel straight
        # through to fetch_fn as if it were a period string.
        assert _FROM_TO not in fetched_periods
        assert past_window_bounds(str(captured["fetch_period"])) == (
            datetime(2024, 5, 1, tzinfo=timezone.utc),
            datetime(2024, 6, 30, 23, 59, 59, tzinfo=timezone.utc),
        )
        assert captured["series"] == {"TSLA": [data["TSLA"][1]]}
        assert captured["xlim"] == (
            datetime(2024, 5, 1, tzinfo=timezone.utc),
            datetime(2024, 6, 30, 23, 59, 59, tzinfo=timezone.utc),
        )
        assert "2024-05..2024-06" in option_values

    async def test_open_ended_range_uses_a_sized_duration_not_max(self) -> None:
        """Regression test: leaving "To" blank (so the window reaches
        "now") must not fetch "max" -- Yahoo silently coarsens interval=1d
        data to monthly/quarterly bars for range=max on long-lived
        tickers, even when the actual requested window is narrow."""
        fetched_periods: list[str] = []

        def fetch(cols: list[str], period: str) -> dict:  # type: ignore[type-arg]
            fetched_periods.append(period)
            return {c: make_series() for c in cols}

        with patch("termseries.tui._render_png", return_value=_SMALL_PNG):
            async with _make_app(fetch_fn=fetch).run_test() as pilot:
                await pilot.pause()
                pilot.app.query(Select)[0].value = _FROM_TO
                await pilot.pause()
                pilot.app.screen.query_one("#from-input", Input).value = "2020-01-01"
                await _wait_for_focus(pilot, "from-input")
                await pilot.press("enter")
                await pilot.pause()
                await _wait_for_focus(pilot, "to-input")
                await pilot.press("enter")
                await pilot.pause()

        assert "max" not in fetched_periods
        assert any(re.fullmatch(r"\d+d", p) for p in fetched_periods)

    async def test_sentinel_never_reaches_fetch_fn_as_a_period(self) -> None:
        """Regression test for a real bug: an Input.Submitted event fired
        while the Period select still holds the raw '__from_to__' sentinel
        (e.g. one that reaches the app before the modal has replaced it
        with the real range label) must not be treated as a period -- it
        used to be passed straight through to fetch_fn, which then called
        parse_period('__from_to__') and raised 'Invalid period ...'."""
        calls: list[str] = []

        def fetch(cols: list[str], period: str) -> dict:  # type: ignore[type-arg]
            calls.append(period)
            return {c: make_series() for c in cols}

        with patch("termseries.tui._render_png", return_value=_SMALL_PNG):
            async with _make_app(fetch_fn=fetch).run_test() as pilot:
                await pilot.pause()
                calls.clear()
                pilot.app.query(Select)[0].value = _FROM_TO
                await pilot.pause()
                # Simulate the sentinel still being selected when something
                # triggers a re-fetch (e.g. a stray bubbled Input.Submitted).
                pilot.app.callback(*pilot.app._get_selections())
                await pilot.pause()

        assert calls == []

    async def test_from_later_than_to_warns_and_reverts(self) -> None:
        """A from-date after the to-date is rejected without changing period."""
        with patch("termseries.tui._render_png", return_value=_SMALL_PNG):
            async with _make_app().run_test() as pilot:
                await pilot.pause()
                pilot.app.query(Select)[0].value = "1mo"
                await pilot.pause()
                pilot.app.query(Select)[0].value = _FROM_TO
                await pilot.pause()
                pilot.app.screen.query_one("#from-input", Input).value = "2024-06"
                pilot.app.screen.query_one("#to-input", Input).value = "2024-05"
                await _wait_for_focus(pilot, "from-input")
                await pilot.press("enter")
                await pilot.pause()
                await _wait_for_focus(pilot, "to-input")
                await pilot.press("enter")
                await _wait_for_screen_count(pilot, 1)
                assert pilot.app.is_running
                assert len(pilot.app.screen_stack) == 1
                assert pilot.app.query(Select)[0].value == "1mo"


class TestInitialRange:
    """--from/--to at launch (-i) is seeded as a Period entry, not rejected."""

    async def test_initial_range_preselected_and_filters_data(self) -> None:
        data = {
            "TSLA": [
                (datetime(2024, 1, 1, tzinfo=timezone.utc), 1.0),
                (datetime(2024, 5, 15, tzinfo=timezone.utc), 2.0),
                (datetime(2024, 12, 1, tzinfo=timezone.utc), 3.0),
            ]
        }
        captured: dict[str, object] = {}

        def fetch(cols: list[str], period: str) -> dict:  # type: ignore[type-arg]
            return {c: list(data["TSLA"]) for c in cols}

        def render(series: object, *args: object, **kwargs: object) -> bytes:
            captured["series"] = series
            captured["xlim"] = kwargs["xlim"]
            return _SMALL_PNG

        with patch("termseries.tui._render_png", side_effect=render):
            async with _make_app(
                fetch_fn=fetch,
                initial_range=(
                    datetime(2024, 5, 1, tzinfo=timezone.utc),
                    datetime(2024, 6, 30, 23, 59, 59, tzinfo=timezone.utc),
                ),
                initial_range_label="2024-05..2024-06",
            ).run_test() as pilot:
                await pilot.pause()
                option_values = {v for _, v in pilot.app.query(Select)[0]._options}
                selected = pilot.app.query(Select)[0].value

        assert selected == "2024-05..2024-06"
        assert "2024-05..2024-06" in option_values
        assert captured["series"] == {"TSLA": [data["TSLA"][1]]}
        assert captured["xlim"] == (
            datetime(2024, 5, 1, tzinfo=timezone.utc),
            datetime(2024, 6, 30, 23, 59, 59, tzinfo=timezone.utc),
        )

    async def test_open_ended_initial_range_fetches_sized_period_not_max(self) -> None:
        """Regression test: initial_range=(start, None) (open-ended --from,
        no --to) must make callback() fetch a properly sized rolling
        duration, not period="max" -- Yahoo silently coarsens interval=1d
        bars for range=max on long-lived tickers, even for a narrow window."""
        fetched_periods: list[str] = []

        def fetch(cols: list[str], period: str) -> dict:  # type: ignore[type-arg]
            fetched_periods.append(period)
            return {c: make_series() for c in cols}

        with patch("termseries.tui._render_png", return_value=_SMALL_PNG):
            async with _make_app(
                fetch_fn=fetch,
                initial_range=(datetime(2022, 1, 1, tzinfo=timezone.utc), None),
                initial_range_label="2022-01-01..now",
            ).run_test() as pilot:
                await pilot.pause()

        assert fetched_periods
        assert fetched_periods[0] != "max"
        assert parse_period(fetched_periods[0]) is not None
