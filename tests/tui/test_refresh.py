"""Rendering, redraws, mode changes and error recovery."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from textual.widgets import Input, Select

from tests.conftest import make_series
from tests.tui.support import (
    _SMALL_PNG,
    _fake_fetch,
    _make_app,
    _wait_until,
)


class TestTitleOption:
    async def test_custom_title_passed_to_render(self) -> None:
        captured: dict[str, object] = {}

        def render(series: object, *args: object, **kwargs: object) -> bytes:
            captured["title"] = kwargs.get("title")
            return _SMALL_PNG

        with patch("termseries.tui._render_png", side_effect=render):
            async with _make_app(title="Custom Title").run_test() as pilot:
                await pilot.pause()

        assert captured["title"] == "Custom Title"

    async def test_no_title_passes_none(self) -> None:
        captured: dict[str, object] = {"title": "sentinel"}

        def render(series: object, *args: object, **kwargs: object) -> bytes:
            captured["title"] = kwargs.get("title")
            return _SMALL_PNG

        with patch("termseries.tui._render_png", side_effect=render):
            async with _make_app().run_test() as pilot:
                await pilot.pause()

        assert captured["title"] is None


class TestLegendOption:
    async def test_default_shows_legend(self) -> None:
        captured: dict[str, object] = {}

        def render(series: object, *args: object, **kwargs: object) -> bytes:
            captured["show_legend"] = kwargs.get("show_legend")
            return _SMALL_PNG

        with patch("termseries.tui._render_png", side_effect=render):
            async with _make_app().run_test() as pilot:
                await pilot.pause()

        assert captured["show_legend"] is True

    async def test_legend_false_disables_legend(self) -> None:
        captured: dict[str, object] = {}

        def render(series: object, *args: object, **kwargs: object) -> bytes:
            captured["show_legend"] = kwargs.get("show_legend")
            return _SMALL_PNG

        with patch("termseries.tui._render_png", side_effect=render):
            async with _make_app(legend=False).run_test() as pilot:
                await pilot.pause()

        assert captured["show_legend"] is False


class TestErrorRecovery:
    async def test_error_from_bad_ticker_does_not_swallow_next_period_change(
        self,
    ) -> None:
        """A fetch error unrelated to Mode must not leave the revert-guard
        stuck, which would silently swallow the next real dropdown change."""
        calls: list[str] = []

        def flaky_fetch(cols: list[str], period: str) -> dict:  # type: ignore[type-arg]
            if cols == ["BAD"]:
                raise RuntimeError("bad ticker")
            calls.append(period)
            return {c: make_series() for c in cols}

        with patch("termseries.tui._render_png", return_value=_SMALL_PNG):
            async with _make_app(fetch_fn=flaky_fetch).run_test() as pilot:
                await pilot.pause()
                inp = pilot.app.query_one("#tickers", Input)
                await pilot.click("#tickers")
                inp.clear()
                inp.value = "BAD"
                await pilot.press("enter")
                await pilot.pause()
                assert pilot.app.is_running

                # Fix the ticker so the *next* trigger would succeed if it
                # actually fires -- isolates the revert-guard bug from the
                # unrelated fact that "BAD" keeps failing.
                inp.value = "TSLA"

                # A subsequent, unrelated Period change must still take effect.
                pilot.app.query(Select)[0].value = "1mo"
                await pilot.pause()

        assert "1mo" in calls


class TestResize:
    async def test_resize_schedules_debounced_rerender(self) -> None:
        """A resize after data has loaded arms the debounce timer."""
        with patch("termseries.tui._render_png", return_value=_SMALL_PNG):
            async with _make_app().run_test() as pilot:
                await pilot.pause()
                if pilot.app._last_data is not None:
                    pilot.app.on_resize(None)  # event fields are unused
                    assert pilot.app._resize_timer is not None


def _multi_year_series() -> list[tuple[datetime, float]]:
    start = datetime(2022, 1, 1, tzinfo=timezone.utc)
    return [(start + timedelta(days=i), 100.0 + i) for i in range(3 * 365)]


class TestSeasonalMode:
    async def test_seasonal_mode_wraps_data_and_passes_cycle(self) -> None:
        """--mode seasonal reshapes the series dict before rendering and
        threads --cycle through to _render_png, without a --cycle widget."""
        captured: dict[str, object] = {}

        def fetch(cols: list[str], period: str) -> dict:  # type: ignore[type-arg]
            return {c: _multi_year_series() for c in cols}

        def render(series: object, *args: object, **kwargs: object) -> bytes:
            captured["series"] = series
            captured["cycle"] = kwargs.get("cycle")
            captured["mode"] = kwargs.get("mode")
            return _SMALL_PNG

        with patch("termseries.tui._render_png", side_effect=render):
            async with _make_app(
                fetch_fn=fetch, mode="seasonal", cycle="year"
            ).run_test() as pilot:
                await pilot.pause()

        assert captured["mode"] == "seasonal"
        assert captured["cycle"] == "year"
        series = captured["series"]
        assert isinstance(series, dict)
        assert set(series.keys()) == {"TSLA (2022)", "TSLA (2023)", "TSLA (2024)"}

    async def test_seasonal_mode_defaults_cycle_when_none_given(self) -> None:
        """No --cycle menu entry exists yet; omitting it still works and
        falls back to yearly wrapping."""
        captured: dict[str, object] = {}

        def fetch(cols: list[str], period: str) -> dict:  # type: ignore[type-arg]
            return {c: _multi_year_series() for c in cols}

        def render(series: object, *args: object, **kwargs: object) -> bytes:
            captured["series"] = series
            return _SMALL_PNG

        with patch("termseries.tui._render_png", side_effect=render):
            async with _make_app(
                fetch_fn=fetch, mode="seasonal", cycle=None
            ).run_test() as pilot:
                await pilot.pause()

        series = captured["series"]
        assert isinstance(series, dict)
        assert set(series.keys()) == {"TSLA (2022)", "TSLA (2023)", "TSLA (2024)"}

    async def test_seasonal_mode_short_span_warns(self) -> None:
        """A cycle as long as the whole data span notifies rather than
        crashing (mirrors the one-shot CLI's stderr warning)."""

        def fetch(cols: list[str], period: str) -> dict:  # type: ignore[type-arg]
            return {c: make_series() for c in cols}

        notifications: list[str] = []

        with patch("termseries.tui._render_png", return_value=_SMALL_PNG):
            async with _make_app(
                fetch_fn=fetch, mode="seasonal", cycle="year"
            ).run_test() as pilot:
                await pilot.pause()
                pilot.app.notify = lambda msg, **kw: notifications.append(msg)  # type: ignore[method-assign]
                pilot.app.query_one("#tickers", Input).focus()
                await pilot.press("enter")
                await pilot.pause()

        assert any("only one chunk" in n for n in notifications)


async def test_rank_options_forwarded_to_renderer() -> None:
    with patch("termseries.tui._render_png", return_value=_SMALL_PNG) as render:
        async with _make_app(
            mode="rank", rank_ties="curved", rank_one="bottom", line_style="step-mid"
        ).run_test() as pilot:
            await pilot.pause()
        assert render.called
        options = render.call_args.kwargs
        assert options["mode"] == "rank"
        assert options["rank_ties"] == "curved"
        assert options["rank_one"] == "bottom"
        assert options["line_style"] == "step-mid"


async def test_redraw_reuses_applied_inputs_and_reload_fetches_fresh():
    from unittest.mock import Mock

    fetch = Mock(side_effect=_fake_fetch)
    with patch("termseries.tui._render_png", return_value=_SMALL_PNG):
        async with _make_app(fetch_fn=fetch).run_test() as pilot:
            await pilot.pause()
            count = fetch.call_count
            pilot.app.query_one("#tickers", Input).value = "UNSUBMITTED"
            selects = pilot.app.query(Select)
            selects[1].value = "2:1"
            selects[2].value = "indexed"
            selects[3].value = "Set2"
            await pilot.pause()
            assert fetch.call_count == count
            assert list(pilot.app._last_data) == ["TSLA"]
            pilot.app._reload_tick()
            await _wait_until(lambda: fetch.call_count == count + 1)
            fetch.assert_called_with(["TSLA"], "7d")


async def test_indexed_baseline_choices_reuse_observations():
    from unittest.mock import Mock

    fetch = Mock(side_effect=_fake_fetch)
    with patch("termseries.tui._render_png", return_value=_SMALL_PNG) as render:
        async with _make_app(
            fetch_fn=fetch, mode="indexed", baseline="2026-01-02"
        ).run_test() as pilot:
            await pilot.pause()
            select = pilot.app.query(Select)[2]
            assert select.value == "indexed-2026-01-02"
            count = fetch.call_count
            for key, baseline in [
                ("indexed-end", "end"),
                ("indexed", "start"),
                ("indexed-2026-01-02", "2026-01-02"),
            ]:
                select.value = key
                await pilot.pause()
                assert render.call_args.kwargs["mode"] == "indexed"
                assert render.call_args.kwargs["baseline"] == baseline
            assert fetch.call_count == count
