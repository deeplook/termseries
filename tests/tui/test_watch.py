"""Watch policies, file checks and background refreshes."""

from __future__ import annotations

import os
import threading
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch

import pytest
from textual.widgets import Input, Select, Static

from termseries.cli import fetch_csv_series
from termseries.tui.watch import (
    FileWatcher,
    WatchPolicy,
    describe,
    matched_interval,
    retry_delay,
    watch_policy,
)
from termseries.types import TimeSeries
from tests.tui.support import (
    _SMALL_PNG,
    _fake_fetch,
    _make_app,
    _wait_for_screen_count,
    _wait_until,
)

START = datetime(2024, 1, 1, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _fake_render() -> Any:
    with patch("termseries.tui._render_png", return_value=_SMALL_PNG) as render:
        yield render


def _spaced(seconds: float, count: int = 30) -> TimeSeries:
    return [(START + timedelta(seconds=i * seconds), float(i)) for i in range(count)]


def _status(app: Any) -> str:
    return str(app.screen_stack[0].query_one("#watch-status", Static).render())


# --- Policies -------------------------------------------------------------


@pytest.mark.parametrize(
    ("source", "options", "policy"),
    [
        ("yahoo", {}, WatchPolicy("poll", 60)),
        ("polymarket", {}, WatchPolicy("poll", 60)),
        ("yahoo", {"interval": 45}, WatchPolicy("poll", 45)),
        ("hass", {}, WatchPolicy("matched", 60)),
        ("hass", {"interval": 5}, WatchPolicy("poll", 5)),
        ("hass", {"statistics": True}, WatchPolicy("poll", 300)),
        ("csv", {}, WatchPolicy("files")),
        ("obsidian", {}, None),
    ],
)
def test_policy_per_source(
    source: str, options: dict[str, Any], policy: WatchPolicy | None
) -> None:
    assert watch_policy(source, **options) == policy


@pytest.mark.parametrize(
    ("spacings", "expected"),
    [([45], 45), ([3600, 30], 30), ([1], 10), ([86400], 300)],
)
def test_matched_interval(spacings: list[int], expected: int) -> None:
    data = {str(s): _spaced(s) for s in spacings}
    assert matched_interval(data) == expected


def test_matched_interval_needs_three_finite_points() -> None:
    gap = [(START + timedelta(seconds=5), float("nan"))]
    assert matched_interval({"a": _spaced(20, 2) + gap}) == 60
    # Only the latest observations count.
    old = [(START - timedelta(days=30 - i), 0.0) for i in range(20)]
    assert matched_interval({"a": old + _spaced(20)}) == 20


def test_retry_delay_grows_and_never_polls_faster() -> None:
    assert [retry_delay(60, n) for n in (0, 1, 2, 3, 4, 99)] == [
        60,
        120,
        240,
        480,
        600,
        600,
    ]
    assert retry_delay(3600, 3) == 3600


def test_describe() -> None:
    assert [describe(s) for s in (45, 120, 90)] == ["45s", "2m", "1m30s"]


# --- Files ----------------------------------------------------------------


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture()
def watched(tmp_path: Path) -> tuple[Path, FileWatcher, Clock]:
    path = tmp_path / "data.csv"
    path.write_text("2024-01-01,1\n", encoding="utf-8")
    clock = Clock()
    watcher = FileWatcher(clock)
    state = watcher.check([str(path)])
    assert state is not None
    watcher.mark_drawn(state)
    clock.now += 10
    return path, watcher, clock


def _append(path: Path, text: str) -> None:
    with path.open("a", encoding="utf-8", newline="") as stream:
        stream.write(text)


def test_unchanged_file_is_not_read(watched: tuple[Path, FileWatcher, Clock]) -> None:
    path, watcher, _ = watched
    with patch("termseries.tui.watch._ends_with_newline") as read:
        assert watcher.check([str(path)]) is None
    read.assert_not_called()


def test_appended_row_and_redraw_limit(
    watched: tuple[Path, FileWatcher, Clock],
) -> None:
    path, watcher, clock = watched
    _append(path, "2024-01-02,2\n")
    state = watcher.check([str(path)])
    assert state is not None
    watcher.mark_drawn(state)
    _append(path, "2024-01-03,3\n")
    assert watcher.check([str(path)]) is None
    clock.now += 1
    assert watcher.check([str(path)]) is not None


def test_half_written_row_waits_for_its_end(
    watched: tuple[Path, FileWatcher, Clock],
) -> None:
    path, watcher, clock = watched
    _append(path, "2024-01-02,12.3")
    assert watcher.check([str(path)]) is None
    clock.now += 0.5
    _append(path, "4\n")
    assert watcher.check([str(path)]) is not None


def test_file_without_final_newline_is_read_eventually(
    watched: tuple[Path, FileWatcher, Clock],
) -> None:
    path, watcher, clock = watched
    _append(path, "2024-01-02,2")
    assert watcher.check([str(path)]) is None
    clock.now += 2
    assert watcher.check([str(path)]) is not None


def test_replaced_and_missing_files(
    watched: tuple[Path, FileWatcher, Clock], tmp_path: Path
) -> None:
    path, watcher, _ = watched
    path.unlink()
    assert watcher.check([str(path)]) is None
    other = tmp_path / "new.csv"
    other.write_text("2024-01-01,9\n", encoding="utf-8")
    os.replace(other, path)
    assert watcher.check([str(path)]) is not None


def test_failed_read_is_retried_later(
    watched: tuple[Path, FileWatcher, Clock],
) -> None:
    path, watcher, clock = watched
    _append(path, "bad\n")
    state = watcher.check([str(path)])
    assert state is not None
    watcher.mark_failed(state)
    clock.now += 2
    assert watcher.check([str(path)]) is None
    clock.now += 4
    assert watcher.check([str(path)]) is not None


# --- App ------------------------------------------------------------------


class Gate:
    """A fetch that blocks once armed, like a slow provider."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.blocked = False
        self.release = threading.Event()

    def __call__(self, columns: list[str], period: str) -> dict[str, TimeSeries]:
        self.calls.append(columns)
        if self.blocked:
            assert self.release.wait(10)
        return _fake_fetch(columns, period)


def _watching(fetch: Callable[..., Any], **options: Any) -> Any:
    options.setdefault("watch", WatchPolicy("poll", 60))
    return _make_app(fetch_fn=fetch, **options)


async def test_blocked_fetch_leaves_the_app_responsive() -> None:
    gate = Gate()
    async with _watching(gate).run_test() as pilot:
        await pilot.pause()
        app, count = pilot.app, len(gate.calls)
        assert "watching 1m" in _status(app)
        gate.blocked = True
        app._reload_tick()
        await _wait_until(lambda: len(gate.calls) == count + 1)
        # Overlapping ticks do not queue up more requests.
        app._reload_tick()
        tickers = app.query_one("#tickers", Input)
        tickers.focus()
        await pilot.press("end", "X")
        assert tickers.value == "TSLAX"
        assert app._fetching
        gate.release.set()
        await _wait_until(lambda: not app._fetching)
        assert len(gate.calls) == count + 1
        assert gate.calls[-1] == ["TSLA"]
        assert tickers.value == "TSLAX"


async def test_result_for_old_inputs_is_dropped() -> None:
    gate = Gate()
    async with _watching(gate).run_test() as pilot:
        await pilot.pause()
        app = pilot.app
        gate.blocked = True
        app._reload_tick()
        await _wait_until(lambda: app._fetching)
        gate.blocked = False
        app.query_one("#tickers", Input).value = "AAPL"
        app.callback(*app._get_selections(), submit=True)
        gate.release.set()
        await _wait_until(lambda: not app._fetching)
        assert list(app._last_data) == ["AAPL"]
        assert app._cache.records[-1][0] == ("AAPL",)
        assert app._reload_timer is not None


async def test_dialog_delays_the_update(_fake_render: Mock) -> None:
    gate = Gate()
    with patch("termseries.tui.app._DIALOG_SECONDS", 0.02):
        async with _watching(gate).run_test() as pilot:
            await pilot.pause()
            app = pilot.app
            gate.blocked = True
            app._reload_tick()
            await _wait_until(lambda: app._fetching)
            app.action_show_help()
            await _wait_for_screen_count(pilot, 2)
            drawn = _fake_render.call_count
            gate.release.set()
            await pilot.pause(0.1)
            assert _fake_render.call_count == drawn
            await pilot.press("a")
            await _wait_for_screen_count(pilot, 1)
            await _wait_until(lambda: not app._fetching)
            # The held result is drawn once the dialog closes; a slower
            # platform may add a redraw of its own.
            assert _fake_render.call_count > drawn


async def test_failures_keep_the_chart_and_notify_once() -> None:
    fetch = Mock(side_effect=_fake_fetch)
    async with _watching(fetch).run_test() as pilot:
        await pilot.pause()
        app = pilot.app
        png = app._last_png
        fetch.side_effect = RuntimeError("offline")
        with patch.object(app, "notify") as notify:
            for failures in (1, 2):
                app._reload_tick()
                await _wait_until(lambda n=failures: app._failures == n)
            notify.assert_called_once()
            assert "offline" in notify.call_args.args[0]
            assert app._last_png is png
            assert "retrying in 4m" in _status(app)
            fetch.side_effect = _fake_fetch
            app._reload_tick()
            await _wait_until(lambda: app._failures == 0)
            assert notify.call_count == 2
        assert "watching 1m" in _status(app)


async def test_ctrl_r_pauses_and_resumes() -> None:
    fetch = Mock(side_effect=_fake_fetch)
    async with _watching(fetch).run_test() as pilot:
        await pilot.pause()
        app, count = pilot.app, fetch.call_count
        app.action_toggle_reload()
        assert _status(app).startswith("paused")
        assert app._reload_timer is None
        app.action_toggle_reload()
        # Resuming catches up at once.
        await _wait_until(lambda: fetch.call_count == count + 1)


async def test_ended_range_is_not_fetched_again() -> None:
    fetch = Mock(side_effect=_fake_fetch)
    ended = (START, START + timedelta(days=30))
    async with _watching(
        fetch, initial_range=ended, initial_range_label="past"
    ).run_test() as pilot:
        await pilot.pause()
        app, count = pilot.app, fetch.call_count
        assert "range has ended" in _status(app)
        app._reload_tick()
        assert not app._fetching
        assert fetch.call_count == count


async def test_open_range_draws_the_fetched_data() -> None:
    fetch = Mock(side_effect=_fake_fetch)
    async with _watching(
        fetch, initial_range=(START, None), initial_range_label="open"
    ).run_test() as pilot:
        await pilot.pause()
        app, count = pilot.app, fetch.call_count
        app._reload_tick()
        # The fetch period can roll over between the request and its arrival.
        with patch("termseries.tui.refresh.fetch_window", side_effect=AssertionError):
            await _wait_until(lambda: not app._fetching)
        assert app._failures == 0
        assert fetch.call_count == count + 1


async def test_matched_status_uses_the_observations() -> None:
    def fetch(columns: list[str], period: str) -> dict[str, TimeSeries]:
        return {name: _spaced(20) for name in columns}

    async with _watching(fetch, watch=WatchPolicy("matched")).run_test() as pilot:
        await pilot.pause()
        assert "watching 20s" in _status(pilot.app)


async def test_notice_without_watch() -> None:
    with patch("termseries.tui.app.TermSeriesApp.notify") as notify:
        async with _make_app(watch_notice="not followed").run_test() as pilot:
            await pilot.pause()
            assert notify.call_args.args == ("not followed",)
            assert pilot.app._reload_timer is None
            assert not pilot.app.query("#watch-status")


async def test_csv_redraws_when_a_row_is_appended(tmp_path: Path) -> None:
    path = tmp_path / "live.csv"
    path.write_text("2024-01-01,1\n2024-01-02,2\n", encoding="utf-8")
    fetch = Mock(side_effect=fetch_csv_series)
    with patch("termseries.tui.watch.FILE_REDRAW_SECONDS", 0):
        async with _watching(
            fetch,
            watch=WatchPolicy("files"),
            initial_columns=[str(path)],
            period="max",
        ).run_test() as pilot:
            await pilot.pause()
            app, count = pilot.app, fetch.call_count
            assert "watching files" in _status(app)
            app._reload_tick()
            assert not app._fetching
            _append(path, "2024-01-03,3\n")
            app._reload_tick()
            await _wait_until(lambda: len(app._last_data["live"]) == 3)
            assert fetch.call_count == count + 1
            # A broken row keeps the last chart.
            _append(path, "oops\n")
            app._reload_tick()
            await _wait_until(lambda: app._failures == 1)
            assert len(app._last_data["live"]) == 3
            assert "cannot read files" in _status(app)


async def test_csv_input_change_reads_the_file_again(tmp_path: Path) -> None:
    paths = [tmp_path / "a.csv", tmp_path / "b.csv"]
    for path in paths:
        path.write_text("2024-01-01,1\n2024-01-02,2\n", encoding="utf-8")
    async with _watching(
        fetch_csv_series,
        watch=WatchPolicy("files"),
        initial_columns=[str(paths[0])],
        period="max",
    ).run_test() as pilot:
        await pilot.pause()
        app = pilot.app

        def select(path: Path) -> None:
            app.query_one("#tickers", Input).value = f"'{path}'"
            app.callback(*app._get_selections(), submit=True)

        select(paths[1])
        _append(paths[0], "2024-01-03,3\n")
        select(paths[0])
        assert len(app._last_data["a"]) == 3


async def test_redraws_during_watch_use_the_cache() -> None:
    fetch = Mock(side_effect=_fake_fetch)
    async with _watching(fetch).run_test() as pilot:
        await pilot.pause()
        count = fetch.call_count
        pilot.app.query(Select)[2].value = "indexed"
        await pilot.pause()
        assert fetch.call_count == count
