"""Textual controls, interaction state and refresh scheduling."""

from __future__ import annotations

import shlex
import threading
import time
from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import partial
from io import BytesIO
from typing import Any

from PIL import Image as PILImage
from textual import events
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal
from textual.timer import Timer
from textual.widgets import Input, Select, Static
from textual.widgets._select import SelectOverlay

from termseries.chart.choices import mode_choice, mode_choices
from termseries.cli.validation import _parse_ratio
from termseries.terminal.environment import _is_docker, _is_ssh_session
from termseries.terminal.geometry import _png_dimensions
from termseries.timeseries.cache import ObservationCache
from termseries.timeseries.periods import (
    parse_time_bound,
    parse_user_period,
    resolve_tz,
)
from termseries.tui import TuiConfig
from termseries.tui.ghostty import GhosttyImage
from termseries.tui.refresh import fetch_period_for, refresh_chart
from termseries.tui.screens import FromToScreen, HelpScreen
from termseries.tui.watch import (
    FILE_CHECK_SECONDS,
    FileWatcher,
    Signature,
    describe,
    matched_interval,
    retry_delay,
    signature,
)
from termseries.types import ColorCycle, TimeSeries

_CUSTOM = "__custom__"
_FROM_TO = "__from_to__"
#: How often to look whether an open dialog has closed.
_DIALOG_SECONDS = 0.5


@dataclass(frozen=True)
class _Request:
    """The selection a background fetch is for, and the file state it reads."""

    inputs: tuple[str, ...]
    period: str
    fetch_period: str
    files: Signature | None = None


class TermSeriesApp(App[None]):
    BINDINGS = [
        ("escape", "quit", "Quit"),
        ("ctrl+d", "quit", "Quit"),
        ("ctrl+c", "request_quit", "Quit"),
        # override Textual's built-in ctrl+q quit
        Binding("ctrl+q", "noop", show=False, priority=True),
        ("?", "show_help", "Help"),
        ("ctrl+h", "show_help", "Help"),
        ("left", "focus_previous", "Previous"),
        ("right", "focus_next", "Next"),
        ("ctrl+y", "yank", "Copy"),
        ("ctrl+r", "toggle_reload", "Reload"),
    ]

    _last_png: bytes | None = None
    _last_ctrl_c: float | None = None
    _last_data: dict[str, TimeSeries] | None = None
    _last_mode: str = "absolute"
    _reverting: bool = False
    # Set while automatic reloads are on, including during a fetch.
    _reload_timer: Timer | None = None
    _fetching: bool = False
    _failures: int = 0
    _updated_at: datetime | None = None
    _resize_timer: Timer | None = None

    CSS = """
    Select {
        border: none;
        margin-right: 1;
    }
    SelectCurrent {
        border: none;
        background: #4a6a8a;
    }
    Select:focus SelectCurrent {
        background: #6a9aca;
    }
    #menu {
        height: auto;
    }
    #tickers {
        border: none;
        background: #4a6a8a;
        width: 1fr;
        height: 1;
    }
    #tickers:focus {
        background: #6a9aca;
    }
    #chart {
        width: 1fr;
        height: 1fr;
    }
    #watch-status {
        width: auto;
        height: 1;
        margin-left: 1;
        color: $text-muted;
    }
    #custom-period {
        display: none;
        width: 20;
        height: 1;
        border: none;
        background: #6a9aca;
        padding: 0 1;
    }
    """

    _last_period_value: str | None = None

    def __init__(self, config: TuiConfig, *, ghostty: bool) -> None:
        super().__init__()
        self.settings = config
        self._cache = ObservationCache(config.fetch_fn, config.cache_resolution)
        self._applied_inputs = list(config.initial_columns or [])
        self._reload_interval = config.reload_interval or 30
        self._files = (
            FileWatcher()
            if config.watch is not None and config.watch.kind == "files"
            else None
        )
        self._ghostty = ghostty
        if ghostty:
            self._image_type: Any = GhosttyImage
        else:
            from textual_image.widget import Image

            self._image_type = Image
        self._explicit_ranges: dict[str, tuple[datetime | None, datetime | None]] = {}
        if config.initial_range is not None and config.initial_range_label is not None:
            self._explicit_ranges[config.initial_range_label] = config.initial_range

    def compose(self) -> ComposeResult:

        initial_columns = self.settings.initial_columns
        period_choices = self.settings.period_choices
        initial_range_label = self.settings.initial_range_label
        period = self.settings.period
        ratio = self.settings.ratio
        mode = self.settings.mode
        colors = self.settings.colors
        has_columns = bool(initial_columns)
        with Horizontal(id="menu"):
            periods = list(period_choices)
            if period and period not in periods and initial_range_label is None:
                periods.append(period)
            options = [(p, p) for p in periods] + [
                ("custom…", _CUSTOM),
                ("from-to…", _FROM_TO),
            ]
            if initial_range_label is not None:
                # --from/--to was passed on launch: seed it as its own
                # Period entry (matching the label _resolve_time_range
                # built and _explicit_ranges keys above) rather than
                # rejecting it outright.
                options = [
                    *options[:-1],
                    (initial_range_label, initial_range_label),
                    options[-1],
                ]
            s1: Select[str] = Select(options, prompt="Period", allow_blank=True)
            if initial_range_label is not None:
                s1.value = initial_range_label
            elif period and period in periods:
                s1.value = period
            elif has_columns:
                s1.value = periods[0]
            max_len1 = max([len(label) for label, _ in options] + [len("Period")])
            # +8, not +6 like the other dropdowns: with this many options the
            # overlay scrolls, and its scrollbar eats extra width that a
            # non-scrolling dropdown (Ratio, Mode, Colors) doesn't need to
            # budget for.
            s1.styles.width = max_len1 + 8
            yield s1
            yield Input(placeholder="e.g. 14d, 2w", id="custom-period")

            ratios = ["fit", "4:1", "3:1", "2:1"]
            s2 = Select.from_values(ratios, prompt="Ratio", allow_blank=True)
            if ratio:
                ratio_str = f"{ratio[0]}:{ratio[1]}"
                if ratio_str in ratios:
                    s2.value = ratio_str
                else:
                    s2 = Select.from_values(
                        [ratio_str, *ratios], prompt="Ratio", allow_blank=True
                    )
                    s2.value = ratio_str
            elif has_columns:
                s2.value = "fit"
            max_len2 = max(len(v) for v in [*ratios, "Ratio"])
            s2.styles.width = max_len2 + 6
            yield s2

            modes = mode_choices(self.settings.baseline)
            mode = mode_choice(mode or "absolute", self.settings.baseline)
            s_mode = Select(
                [
                    (label if key.startswith("indexed") else key, key)
                    for key, label in modes.items()
                ],
                prompt="Mode",
                allow_blank=True,
            )
            s_mode.value = mode if mode and mode in modes else "absolute"
            max_len_mode = max(len(v) for v in [*modes.values(), "Mode"])
            s_mode.styles.width = max_len_mode + 6
            yield s_mode

            color_options = [item.value for item in ColorCycle]
            s3 = Select.from_values(color_options, prompt="Colors", allow_blank=True)
            s3.value = colors if colors and colors in color_options else "tab10"
            max_len3 = max(len(v) for v in [*color_options, "Colors"])
            s3.styles.width = max_len3 + 6
            yield s3

            default_text = (
                " ".join(shlex.quote(c) for c in initial_columns)
                if initial_columns
                else ""
            )
            yield Input(placeholder="...", value=default_text, id="tickers")
            if self.settings.watch is not None:
                yield Static("", id="watch-status", markup=False)

        yield self._image_type(id="chart")

    def callback(
        self,
        period: str | None,
        ratio: str | None,
        mode: str | None = None,
        color_cycle: str | None = None,
        *,
        refresh: bool = False,
        submit: bool = False,
        fetched: _Request | None = None,
    ) -> None:
        """Draw the selection, fetching what the cache does not hold.

        *fetched* marks a redraw after a background fetch, whose caller reports
        the errors.
        """
        if period is None:
            return
        chart = self.query_one("#chart", self._image_type)
        from textual_image._terminal import get_cell_size

        cell = get_cell_size()
        w_cells = self.size.width
        h_cells = self.size.height - 2  # subtract menu row
        w_px = max(w_cells * cell.width, 1)
        h_px = max(h_cells * cell.height, 1)
        # Keep figure at a fixed 12-inch width and scale DPI to hit the
        # target pixel width.  This keeps font sizes proportional.
        _base_width_in = 12.0
        _save_dpi = w_px / _base_width_in
        if ratio == "fit":
            # Pass pixel dimensions as the ratio so height scales correctly.
            ratio_tuple = (w_px, h_px)
            chart.styles.width = "1fr"
            chart.styles.height = "1fr"
        else:
            ratio_tuple = _parse_ratio(ratio) if ratio else (4, 1)
            chart.styles.width = "auto"
            chart.styles.height = "auto"
        tickers_str = (
            self.query_one("#tickers", Input).value.strip()
            if submit
            else shlex.join(self._applied_inputs)
        )
        if not tickers_str:
            self.notify("Enter at least one ticker symbol", severity="warning")
            return
        try:
            columns = shlex.split(tickers_str)
        except ValueError as exc:
            self.notify(f"Invalid input: {exc}", severity="error")
            return
        files = None
        if self._files is not None and fetched is None:
            # A cached copy of other files could be older than the files are.
            refresh = refresh or columns != self._applied_inputs
            if refresh or self._last_data is None:
                files = signature(self._watched_paths(columns))
        try:
            data, png_bytes = refresh_chart(
                self.settings,
                self._cache,
                columns,
                period,
                explicit_range=self._explicit_ranges.get(period),
                refresh=refresh,
                fetch_period=fetched.fetch_period if fetched else None,
                mode=mode or "absolute",
                ratio_tuple=ratio_tuple,
                color_cycle=color_cycle,
                save_dpi=_save_dpi,
                warn=lambda msg: self.notify(msg, severity="warning"),
            )
        except (ValueError, RuntimeError) as e:
            if fetched is not None:
                raise
            self.notify(str(e), severity="warning")
            mode_select = self.query(Select)[2]
            # Only arm the revert guard if this assignment will actually
            # change the value: Select.value doesn't emit Changed for a
            # no-op assignment, so _reverting would otherwise get stuck
            # True and silently swallow the next real dropdown change.
            if mode_select.value != self._last_mode:
                self._reverting = True
                mode_select.value = self._last_mode
            return
        self._applied_inputs = columns
        self._last_data = data
        self._last_mode = mode or "absolute"
        self._last_png = png_bytes
        img = PILImage.open(BytesIO(png_bytes))
        chart.image = img
        if self._files is not None and files is not None:
            self._files.mark_drawn(files)
        if fetched is None and (refresh or self._updated_at is None):
            self._updated_at = datetime.now()
        self._show_watch_status()

    def _get_selections(
        self,
    ) -> tuple[str | None, str | None, str | None, str | None]:
        selects = self.query(Select)
        raw_period = selects[0].value
        period: str | None = (
            str(raw_period)
            if raw_period not in (Select.BLANK, _CUSTOM, _FROM_TO)
            else None
        )
        ratio: str | None = (
            str(selects[1].value) if selects[1].value != Select.BLANK else None
        )
        mode: str | None = (
            str(selects[2].value) if selects[2].value != Select.BLANK else None
        )
        color_cycle: str | None = (
            str(selects[3].value) if selects[3].value != Select.BLANK else None
        )
        return period, ratio, mode, color_cycle

    def action_noop(self) -> None:
        pass

    def action_show_help(self) -> None:
        self.push_screen(HelpScreen())

    _QUIT_NOTIFY_TIMEOUT = 3.0

    def action_request_quit(self) -> None:
        now = time.monotonic()
        if self._last_ctrl_c is not None and now - self._last_ctrl_c < 2.0:
            self.exit()
        else:
            self._last_ctrl_c = now
            self.notify("Press Ctrl+C again to quit", timeout=self._QUIT_NOTIFY_TIMEOUT)
            self.set_timer(self._QUIT_NOTIFY_TIMEOUT + 0.1, self._redraw_chart)

    def _redraw_chart(self) -> None:
        self.query_one("#chart", self._image_type).refresh()

    def action_yank(self) -> None:
        if self._last_png is None:
            self.notify("No plot to copy", severity="warning")
            return
        try:
            from termseries.tui import _copy_to_clipboard

            _copy_to_clipboard(self._last_png)
            w, h = _png_dimensions(self._last_png)
            msg = f"Plot ({w}x{h}) copied to clipboard"
            if _is_docker():
                msg += " (Docker -- may not reach your local machine)"
            elif _is_ssh_session():
                msg += " (remote -- may not reach your local machine)"
            self.notify(msg)
        except Exception as e:
            self.notify(f"Copy failed: {e}", severity="error")

    def action_toggle_reload(self) -> None:
        if self._reload_timer is not None:
            self._reload_timer.stop()
            self._reload_timer = None
            self.notify("Auto-reload off" if not self.settings.watch else "Watch off")
        elif self.settings.watch is not None:
            # Catch up at once. Textual timers need a positive delay.
            self._schedule_reload(0.01)
            self.notify("Watch on")
        else:
            self._schedule_reload()
            self.notify(f"Auto-reload every {self._reload_interval}s")
        self._show_watch_status()

    @staticmethod
    def _watched_paths(inputs: Sequence[str]) -> list[str]:
        from termseries.sources.csv import _parse_csv_arg

        return [_parse_csv_arg(item)[0] for item in inputs]

    def _reload_delay(self) -> float:
        """Seconds until the next reload, or until the next look at files."""
        watch = self.settings.watch
        if watch is None:
            return self._reload_interval
        if watch.kind == "files":
            return FILE_CHECK_SECONDS
        interval = watch.interval
        if watch.kind == "matched" and self._last_data:
            interval = matched_interval(self._last_data, interval)
        return retry_delay(interval, self._failures)

    def _schedule_reload(self, delay: float | None = None) -> None:
        if self._reload_timer is not None:
            self._reload_timer.stop()
        self._reload_timer = self.set_timer(
            self._reload_delay() if delay is None else delay, self._reload_tick
        )

    def _range_ended(self) -> bool:
        """Whether the chart shows an explicit range that cannot grow."""
        # A dialog may be on top; the controls belong to the main screen.
        period = str(self.screen_stack[0].query(Select)[0].value)
        end = self._explicit_ranges.get(period, (None, None))[1]
        return end is not None and end < datetime.now(timezone.utc)

    def _show_watch_status(self) -> None:
        if self.settings.watch is None:
            return
        if self._reload_timer is None:
            text = "paused"
        elif self._range_ended():
            text = "range has ended"
        elif self._files is not None:
            text = "watching files" if not self._failures else "cannot read files"
        elif self._failures:
            text = f"retrying in {describe(round(self._reload_delay()))}"
        else:
            text = f"watching {describe(round(self._reload_delay()))}"
        if self._updated_at is not None:
            text += f" · {self._updated_at:%H:%M:%S}"
        self.screen_stack[0].query_one("#watch-status", Static).update(text)

    def _reload_request(self) -> _Request | None:
        """What to fetch now, or ``None`` if there is nothing new to expect."""
        period = self._get_selections()[0]
        if period is None or not self._applied_inputs:
            return None
        if self.settings.watch is not None and self._range_ended():
            return None
        files = None
        if self._files is not None:
            files = self._files.check(self._watched_paths(self._applied_inputs))
            if files is None:
                return None
        return _Request(
            tuple(self._applied_inputs),
            period,
            fetch_period_for(
                period, self._explicit_ranges.get(period), datetime.now(timezone.utc)
            ),
            files,
        )

    def _reload_tick(self) -> None:
        """Fetch in the background, so that a slow source never blocks input."""
        if self._fetching:
            return
        if len(self.screen_stack) > 1:
            self._schedule_reload(_DIALOG_SECONDS)
            return
        request = self._reload_request()
        if request is None:
            self._schedule_reload()
            return
        self._fetching = True
        # A daemon thread does not delay quitting while a provider is slow.
        threading.Thread(target=self._fetch, args=(request,), daemon=True).start()

    def _fetch(self, request: _Request) -> None:
        """Runs in a thread and leaves all state, including the cache, to the app."""
        fetched_at = datetime.now(timezone.utc)
        data: dict[str, TimeSeries] = {}
        error = None
        try:
            data = self.settings.fetch_fn(list(request.inputs), request.fetch_period)
        except Exception as exc:
            error = str(exc) or type(exc).__name__
        # The app may have quit in the meantime.
        with suppress(Exception):
            self.call_from_thread(self._finish_fetch, request, data, fetched_at, error)

    def _finish_fetch(
        self,
        request: _Request,
        data: dict[str, TimeSeries],
        fetched_at: datetime,
        error: str | None,
    ) -> None:
        if len(self.screen_stack) > 1:
            self.set_timer(
                _DIALOG_SECONDS,
                partial(self._finish_fetch, request, data, fetched_at, error),
            )
            return
        self._fetching = False
        active = self._reload_timer is not None
        selections = self._get_selections()
        if (tuple(self._applied_inputs), selections[0]) != (
            request.inputs,
            request.period,
        ):
            # The result is for a selection that is no longer shown.
            if active:
                self._schedule_reload()
            return
        if error is None:
            try:
                self._cache.store(
                    list(request.inputs), request.fetch_period, data, fetched_at
                )
                self.callback(*selections, fetched=request)
            except Exception as exc:
                error = str(exc) or type(exc).__name__
        if error is None:
            if self._failures:
                self.notify("Reloading again")
            self._failures = 0
            self._updated_at = datetime.now()
        else:
            if not self._failures:
                self.notify(f"Reload failed: {error}", severity="warning")
            self._failures += 1
        if self._files is not None and request.files is not None:
            if error is None:
                self._files.mark_drawn(request.files)
            else:
                self._files.mark_failed(request.files)
        if active:
            self._schedule_reload()
        self._show_watch_status()

    def on_mount(self) -> None:
        for sel in self.query(Select):
            sel.query_one(SelectOverlay).disable_option_at_index(0)
        if self.settings.initial_columns:
            self.callback(*self._get_selections())
        if self.settings.watch is not None or self.settings.reload_interval > 0:
            self._schedule_reload()
            self._show_watch_status()
        if self.settings.watch_notice is not None:
            self.notify(self.settings.watch_notice, severity="warning", timeout=10)
        if self._ghostty:
            self.call_after_refresh(self._img_cycle)

    def _img_cycle(self) -> None:
        if self._driver and len(self.screen_stack):
            chart = self.screen_stack[0].query_one("#chart", GhosttyImage)
            overlay_active = len(self.screen_stack) > 1 or any(
                w.display for w in self.query(SelectOverlay)
            )
            chart.draw_overlay(self._driver, overlay_active)
        self.call_after_refresh(self._img_cycle)

    def on_select_changed(self, event: Select.Changed) -> None:  # type: ignore[type-arg,unused-ignore]
        if self._reverting:
            self._reverting = False
            return
        period_select: Select[str] = self.query(Select)[0]
        if period_select.value == _CUSTOM:
            custom_input = self.query_one("#custom-period", Input)
            custom_input.value = ""
            custom_input.display = True
            custom_input.focus()
            return
        if period_select.value == _FROM_TO:
            self.push_screen(FromToScreen(), self._accept_from_to)
            return
        self._last_period_value = (
            str(period_select.value) if period_select.value != Select.BLANK else None
        )
        self.callback(*self._get_selections())

    def _hide_custom_input(self) -> None:
        self.query_one("#custom-period", Input).display = False

    def _accept_custom_period(self, value: str) -> None:
        period_select: Select[str] = self.query(Select)[0]
        self._hide_custom_input()
        if not value:
            self._reverting = True
            period_select.value = (
                self._last_period_value if self._last_period_value else Select.BLANK
            )
            return
        try:
            parse_user_period(value)
        except ValueError as e:
            self.notify(str(e), severity="warning")
            self._reverting = True
            period_select.value = (
                self._last_period_value if self._last_period_value else Select.BLANK
            )
            return
        # Add the custom value to the dropdown if not already present
        current_options = list(period_select._options)
        existing_values = {v for _, v in current_options}
        if value not in existing_values:
            new_options = [o for o in current_options if o[1] != _CUSTOM] + [
                (value, value),
                ("custom…", _CUSTOM),
            ]
            period_select.set_options(new_options)  # type: ignore[arg-type]
        self._reverting = True
        period_select.value = value
        self._last_period_value = value
        self._reverting = False
        self.callback(*self._get_selections())

    def _revert_period_select(self) -> None:
        period_select: Select[str] = self.query(Select)[0]
        self._reverting = True
        period_select.value = (
            self._last_period_value if self._last_period_value else Select.BLANK
        )

    def _accept_from_to(self, result: tuple[str, str] | None) -> None:
        if result is None:
            self._revert_period_select()
            return
        from_raw, to_raw = result
        now = datetime.now(timezone.utc)
        resolved_tz = resolve_tz(self.settings.tz)
        try:
            start = (
                parse_time_bound(from_raw, now=now, tz=resolved_tz)
                if from_raw
                else None
            )
            end = (
                parse_time_bound(to_raw, now=now, tz=resolved_tz, round_up=True)
                if to_raw
                else None
            )
        except ValueError as e:
            self.notify(str(e), severity="warning")
            self._revert_period_select()
            return
        if start is not None and end is not None and start > end:
            self.notify("From must not be later than To", severity="warning")
            self._revert_period_select()
            return
        label = f"{from_raw or 'start'}..{to_raw or 'now'}"
        self._explicit_ranges[label] = (start, end)
        period_select: Select[str] = self.query(Select)[0]
        current_options = list(period_select._options)
        existing_values = {v for _, v in current_options}
        if label not in existing_values:
            new_options = [o for o in current_options if o[1] != _FROM_TO] + [
                (label, label),
                ("from-to…", _FROM_TO),
            ]
            period_select.set_options(new_options)  # type: ignore[arg-type]
        self._reverting = True
        period_select.value = label
        self._last_period_value = label
        self._reverting = False
        self.callback(*self._get_selections())

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "custom-period":
            self._accept_custom_period(event.value.strip())
        else:
            self.callback(*self._get_selections(), submit=True)

    def on_key(self, event: events.Key) -> None:
        if event.key == "escape":
            custom_input = self.query_one("#custom-period", Input)
            if custom_input.display:
                self._accept_custom_period("")
                event.prevent_default()
                event.stop()

    def _debounced_rerender(self) -> None:
        self._resize_timer = None
        # self.query() targets the topmost screen; skip while a modal
        # (e.g. HelpScreen) is on top, since it has no Select widgets.
        if self._last_data is not None and len(self.screen_stack) == 1:
            self.callback(*self._get_selections())

    def on_resize(self, event: events.Resize) -> None:
        if self._last_data is None:
            return
        if self._resize_timer is not None:
            self._resize_timer.stop()
        self._resize_timer = self.set_timer(0.15, self._debounced_rerender)
