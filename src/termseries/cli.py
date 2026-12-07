"""Typer CLI application for termseries."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from datetime import datetime, timezone
from functools import partial
from math import gcd
from pathlib import Path
from typing import Annotated, Any

import typer

from termseries.csv_source import fetch_csv_series, resample_series
from termseries.detect import (
    supports_iterm2_inline_images,
    supports_kitty_graphics,
    supports_sixel,
)
from termseries.gaps import apply_gaps
from termseries.hass_source import _detect_unit, expand_entities, fetch_hass_series
from termseries.obsidian_source import fetch_obsidian_series
from termseries.period import (
    TUI_PERIOD_CHOICES,
    parse_period,
    parse_time_bound,
    polymarket_auto_interval,
    polymarket_covering_range,
    resolve_tz,
    xlim_now,
    yahoo_auto_interval,
)
from termseries.polymarket import fetch_polymarket_series
from termseries.render import _output_png, _render_png
from termseries.seasonal import count_cycles, parse_cycle, wrap_series
from termseries.terminal import (
    _VALID_PROTOCOLS,
    _VALID_THEMES,
    _is_docker,
    _is_iterm2,
    _is_kitty,
    _is_sixel_terminal,
    _is_ssh_session,
    _load_config,
    _parse_ratio,
    _terminal_pixel_width,
)
from termseries.tui import _run_interactive
from termseries.types import (
    Backend,
    ColorCycle,
    LineStyle,
    Mode,
    PolymarketInterval,
    TimeSeries,
    YahooInterval,
)
from termseries.yahoo import fetch_yahoo_series

app = typer.Typer(
    help="Render time-series data as terminal plots.",
    invoke_without_command=True,
    context_settings={"help_option_names": ["-h", "--help"]},
    epilog=(
        "Examples:\n\n"
        "  termseries yahoo TSLA AAPL MSFT\n\n"
        "  termseries --mode indexed yahoo --last 1mo TSLA AAPL\n\n"
        "  termseries --mode drawdown yahoo --last 1y TSLA AAPL\n\n"
        "  termseries polymarket will-bitcoin-hit-150k-in-2026\n\n"
        "  termseries csv data.csv --last 30d\n\n"
        "  termseries hass sensor.temperature --last 7d\n\n"
        "  termseries obsidian ~/vault/Daily:mood,weight --last 90d\n"
    ),
)


def _run_source(
    ctx: typer.Context,
    items: list[str],
    period: str,
    fetch_fn: Callable[[list[str], str], dict[str, TimeSeries]],
    *,
    fetching_message: str,
    debug_msg: str | None = None,
    cache_resolution: Callable[[str], str] | None = None,
    interval_label: str | None = None,
    value_unit: str | None = None,
    unit_resolver: Callable[[str], str] | None = None,
    anchor_now: bool = False,
    xlim_fn: Callable[[dict[str, TimeSeries]], Any] | None = None,
    labels_fn: Callable[[dict[str, TimeSeries]], list[str]] | None = None,
    time_range: tuple[datetime | None, datetime | None] | None = None,
    first_period: str | None = None,
    period_label: str | None = None,
) -> None:
    """Run the shared fetch -> gaps -> render -> output pipeline for a source.

    Every source command (yahoo, polymarket, csv, hass, ...) shares this
    pipeline; only the fetch function and a handful of render/TUI options
    differ between them.
    """
    opts = ctx.obj
    display_period = period_label or period

    from termseries.cache import ObservationCache

    observation_cache = ObservationCache(fetch_fn, cache_resolution)

    if opts["serve"]:
        from threading import Lock
        from uuid import uuid4

        from termseries.browser import render_html
        from termseries.viewer import prepare_view
        from termseries.viewer_server import serve_viewer

        snapshots: dict[
            str, tuple[tuple[str, ...], dict[str, TimeSeries], dict[str, str]]
        ] = {}
        latest: dict[tuple[str, ...], str] = {}
        fetch_lock = Lock()

        def load_data(
            symbols: list[str], snapshot: str | None = None, refresh: bool = False
        ) -> tuple[str, dict[str, TimeSeries], dict[str, str]]:
            with fetch_lock:
                key = tuple(symbols)
                if snapshot is not None:
                    record = snapshots.get(snapshot)
                    if record is None or record[0] != key:
                        raise ValueError(
                            "This data snapshot has expired. Use Refresh data."
                        )
                    return snapshot, record[1], record[2]
                token = latest.get(key)
                if not refresh and token in snapshots:
                    record = snapshots[token]
                    return token, record[1], record[2]
                fetched = observation_cache.load(symbols, period, refresh=refresh)
                units = {
                    name: unit_resolver(name) if unit_resolver else value_unit or "USD"
                    for name in fetched
                }
                if not fetched or not any(fetched.values()):
                    raise ValueError(
                        "No observations returned for these source inputs."
                    )
                if len(snapshots) >= 8:
                    expired = next(iter(snapshots))
                    old_key = snapshots.pop(expired)[0]
                    if latest.get(old_key) == expired:
                        latest.pop(old_key)
                token = uuid4().hex
                snapshots[token] = (key, fetched, units)
                latest[key] = token
                return token, fetched, units

        def live_unit(units: dict[str, str]) -> str:
            distinct = set(units.values())
            if len(distinct) > 1:
                raise ValueError(
                    "Incompatible sensor units: "
                    + ", ".join(sorted(distinct))
                    + ". Select sensors with matching units. "
                    "--unit labels data; it does not convert it."
                )
            return next(iter(distinct), value_unit or "USD")

        def filtered_data(fetched: dict[str, TimeSeries]) -> dict[str, TimeSeries]:
            bounds: tuple[datetime | None, datetime | None] | None
            if first_period is not None:
                duration = parse_period(first_period)
                assert duration is not None
                start = min(dt for points in fetched.values() for dt, _ in points)
                bounds = (start, start + duration)
            else:
                bounds = time_range
            if bounds is not None:
                start_bound, end_bound = bounds
                fetched = {
                    name: [
                        (dt, v)
                        for dt, v in points
                        if (start_bound is None or dt >= start_bound)
                        and (end_bound is None or dt <= end_bound)
                    ]
                    for name, points in fetched.items()
                }
            fetched = apply_gaps(fetched, opts["gaps"])
            return fetched

        def render_live(symbols: list[str], refresh: bool = False) -> str:
            snapshot, fetched, units = load_data(symbols, refresh=refresh)
            resolved_unit = live_unit(units)
            return render_html(
                filtered_data(fetched),
                opts["ratio"] or (4, 1),
                display_period,
                controls=True,
                live=True,
                reload_interval=opts["reload"],
                source=ctx.info_name or "source",
                source_inputs=symbols,
                snapshot=snapshot,
                mode=opts["mode"],
                cycle=opts["cycle"],
                color_cycle=opts["colors"],
                tz=opts["tz"],
                theme=opts["theme"],
                line_style=opts["line_style"],
                show_legend=opts["legend"],
                title=opts["title"],
                rank_ties=opts["rank_ties"],
                rank_one=opts["rank_one"],
                ridge_values=opts["ridge_values"],
                ridge_layout=opts["ridge_layout"],
                aligned_values=opts["aligned_values"],
                align=opts["align"] if symbols == items else None,
                value_unit=resolved_unit,
                interval_label=interval_label or "Daily",
            )

        def render_view(symbols: list[str], state: dict[str, Any]) -> dict[str, Any]:
            token = state.get("snapshot")
            if token is not None and not isinstance(token, str):
                raise ValueError("Invalid data snapshot.")
            _, fetched, units = load_data(symbols, snapshot=token)
            data = filtered_data(fetched)
            included = state.get("included", list(data))
            if (
                not isinstance(included, list)
                or not included
                or any(
                    not isinstance(name, str) or name not in data for name in included
                )
            ):
                raise ValueError("Select at least one loaded series for calculations.")
            selected = {
                name: points for name, points in data.items() if name in included
            }
            allowed = {
                "mode",
                "cycle",
                "ridge_values",
                "ridge_layout",
                "rank_ties",
                "line_style",
                "aligned_values",
            }
            settings = {key: value for key, value in state.items() if key in allowed}
            if any(not isinstance(value, str) for value in settings.values()):
                raise ValueError("View settings must be strings.")
            if settings.get("mode", "absolute") not in {mode.value for mode in Mode}:
                raise ValueError("Unknown chart mode.")
            if settings.get("line_style", "linear") not in (
                "linear",
                "step-pre",
                "step-post",
                "step-mid",
            ):
                raise ValueError("Unknown line style.")
            settings.update(
                tz=opts["tz"],
                color_cycle=opts["colors"],
                title=opts["title"],
                value_unit=live_unit({name: units[name] for name in selected}),
                interval_label=interval_label or "Daily",
                align={name: opts["align"][name] for name in selected}
                if symbols == items and opts["align"]
                else None,
            )
            return prepare_view(
                selected, opts["ratio"] or (4, 1), display_period, settings
            )

        try:
            serve_viewer(
                render_live,
                items,
                opts["open_browser"],
                port=opts["port"],
                host=opts["host"],
                view=render_view,
                source=ctx.info_name or "source",
                refresh=lambda inputs: render_live(inputs, refresh=True),
            )
        except OSError as exc:
            raise typer.BadParameter(
                f"Cannot start viewer on port {opts['port']}: {exc}"
            ) from exc
        return

    if opts["interactive"]:
        if first_period is not None:
            raise typer.BadParameter(
                "--first cannot be used with --interactive; use --last or "
                "--from/--to instead."
            )
        interactive_kwargs: dict[str, Any] = {}
        if value_unit is not None:
            interactive_kwargs["value_unit"] = value_unit
        if anchor_now:
            interactive_kwargs["anchor_now"] = True
        if time_range is not None:
            interactive_kwargs["initial_range"] = time_range
            interactive_kwargs["initial_range_label"] = display_period
        if opts["title"] is not None:
            interactive_kwargs["title"] = opts["title"]
        _run_interactive(
            items,
            period_choices=TUI_PERIOD_CHOICES,
            period=period,
            ratio=opts["ratio"],
            mode=opts["mode"],
            cycle=opts["cycle"],
            align=opts["align"],
            aligned_values=opts["aligned_values"],
            rank_ties=opts["rank_ties"],
            rank_one=opts["rank_one"],
            ridge_values=opts["ridge_values"],
            ridge_layout=opts["ridge_layout"],
            legend=opts["legend"],
            colors=opts["colors"],
            fetch_fn=fetch_fn,
            cache_resolution=cache_resolution,
            style_override=opts["style"],
            reload_interval=opts["reload"],
            tz=opts["tz"],
            line_style=opts["line_style"],
            theme=opts["theme"],
            gaps=opts["gaps"],
            **interactive_kwargs,
        )
        raise typer.Exit()

    if debug_msg is not None:
        _debug_echo(debug_msg)
    typer.echo(fetching_message, err=True)
    try:
        data = fetch_fn(items, period)
        if first_period is not None:
            duration = parse_period(first_period)
            assert duration is not None  # validated by _validate_first
            all_ts = [dt for series in data.values() for dt, _ in series]
            first_start = min(all_ts)
            time_range = (first_start, first_start + duration)
        if time_range is not None:
            range_start, range_end = time_range
            data = {
                name: [
                    (dt, value)
                    for dt, value in series
                    if (range_start is None or dt >= range_start)
                    and (range_end is None or dt <= range_end)
                ]
                for name, series in data.items()
            }
            empty = [name for name, series in data.items() if not series]
            if empty:
                raise RuntimeError(
                    "No data left after applying the requested time range "
                    f"for: {', '.join(empty)}."
                )
        data = apply_gaps(data, opts["gaps"])
        cycle_count = None
        if opts["mode"] == "seasonal" and not opts["controls"]:
            cycle_count = count_cycles(data, opts["cycle"], tz=resolve_tz(opts["tz"]))
            wrapped = wrap_series(data, opts["cycle"], tz=resolve_tz(opts["tz"]))
            if len(wrapped) == len(data):
                typer.echo(
                    "Warning: --cycle is as long as or longer than the data "
                    "span; only one chunk was produced per series.",
                    err=True,
                )
            data = wrapped
        r = opts["ratio"] or (4, 1)
        if opts["pixel_size"] is not None and opts["ratio_option"] in (None, "fit"):
            width_px, height_px = opts["pixel_size"]
            divisor = gcd(width_px, height_px)
            r = (width_px // divisor, height_px // divisor)
        render_kwargs: dict[str, Any] = {}
        if opts["controls"]:
            render_kwargs["cycle"] = opts["cycle"]
        if opts["mode"] == "rank":
            render_kwargs["rank_ties"] = opts["rank_ties"]
            render_kwargs["rank_one"] = opts["rank_one"]
        if opts["mode"] == "aligned":
            render_kwargs.update(
                align=opts["align"], aligned_values=opts["aligned_values"]
            )
        if opts["mode"] == "ridge":
            render_kwargs.update(
                cycle=opts["cycle"],
                ridge_values=opts["ridge_values"],
                ridge_layout=opts["ridge_layout"],
            )
        if value_unit is not None:
            render_kwargs["value_unit"] = value_unit
        if interval_label is not None:
            render_kwargs["interval_label"] = interval_label
        if opts["title"] is not None:
            render_kwargs["title"] = opts["title"]
        render_kwargs["show_legend"] = opts["legend"]
        # Real-time xlim/time_range bounds don't apply to the synthetic
        # reference-year axis produced by wrap_series -- compute tight
        # bounds from the wrapped data itself instead, so the plot isn't
        # left with matplotlib's default ~5% autoscale margin on each side.
        if opts["mode"] == "seasonal" and not opts["controls"]:
            render_kwargs["cycle"] = opts["cycle"]
            render_kwargs["cycle_count"] = cycle_count
            all_ts = [dt for series in data.values() for dt, _ in series]
            if len(all_ts) >= 2:
                render_kwargs["xlim"] = (min(all_ts), max(all_ts))
        else:
            if time_range is not None:
                range_start, range_end = time_range
                all_ts = [dt for series in data.values() for dt, _ in series]
                render_kwargs["xlim"] = (
                    range_start or min(all_ts),
                    range_end or max(all_ts),
                )
            elif xlim_fn is not None:
                render_kwargs["xlim"] = xlim_fn(data)
        if opts["backend"] == "plotly":
            from termseries.browser import output_html, render_html

            if opts["pixel_size"] is not None:
                render_kwargs["pixel_size"] = opts["pixel_size"]
            html = render_html(
                data,
                r,
                display_period,
                mode=opts["mode"],
                color_cycle=opts["colors"],
                fit=opts["ratio"] is None
                and opts["pixel_size"] is None
                and not opts["fill"],
                fill=opts["fill"],
                html_fragment=opts["html_fragment"],
                controls=opts["controls"],
                tz=opts["tz"],
                line_style=opts["line_style"],
                theme=opts["theme"],
                **render_kwargs,
            )
            labels = labels_fn(data) if labels_fn is not None else list(data.keys())
            output_html(
                html,
                labels,
                r,
                display_period,
                output=opts["output"],
                open_browser=opts["open_browser"],
            )
            return
        if opts["pixel_size"] is not None:
            width_px, height_px = opts["pixel_size"]
            render_kwargs["figsize"] = (width_px / 100, height_px / 100)
            render_kwargs["save_dpi"] = 100
        elif opts["ratio"] is None:
            from textual_image._terminal import get_cell_size

            size = shutil.get_terminal_size()
            cell = get_cell_size()
            width_px = max(1, size.columns * cell.width)
            # Leave a row for the shell prompt after the inline image.
            height_px = max(1, (size.lines - 1) * cell.height)
            divisor = gcd(width_px, height_px)
            r = (width_px // divisor, height_px // divisor)
            render_kwargs["figsize"] = (width_px / 100, height_px / 100)
            render_kwargs["save_dpi"] = 100
        png = _render_png(
            data,
            r,
            display_period,
            color_cycle=opts["colors"],
            mode=opts["mode"],
            style_override=opts["style"],
            tz=opts["tz"],
            line_style=opts["line_style"],
            theme=opts["theme"],
            **render_kwargs,
        )
        labels = labels_fn(data) if labels_fn is not None else list(data.keys())
        _output_png(
            png,
            labels,
            r,
            display_period,
            copy=opts["copy"],
            output=opts["output"],
            protocol=opts["protocol"],
        )
    except (RuntimeError, ValueError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(1) from None


def _parse_reload(value: str) -> int:
    """Accept integer seconds or a positive integer with s/m/h/d suffix."""
    if value == "0":
        return 0
    match = re.fullmatch(r"([0-9]+)([smhd]?)", value)
    if match and int(match[1]) > 0:
        return int(match[1]) * {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}[match[2]]
    raise typer.BadParameter(
        "Use 0 (off), positive integer seconds, or a duration such as 30s, 5m, 1h, 1d."
    )


def _validate_period(value: str | None) -> str | None:
    """Typer callback that validates a free-form period string."""
    if value is None:
        return None
    try:
        parse_period(value)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    return value


def _resolve_pixel_size(
    ratio: tuple[int, int] | None,
    width: int | None,
    height: int | None,
) -> tuple[int, int] | None:
    """Resolve requested pixel dimensions, using the selected chart ratio."""
    if width is None and height is None:
        return None
    ratio_w, ratio_h = ratio or (4, 1)
    if width is None:
        assert height is not None
        width = max(1, round(height * ratio_w / ratio_h))
    elif height is None:
        height = max(1, round(width * ratio_h / ratio_w))
    elif ratio is not None and abs(width / height - ratio_w / ratio_h) > 0.01:
        raise typer.BadParameter(
            "--width and --height do not match --ratio; omit --ratio to set both "
            "dimensions."
        )
    return width, height


def _validate_first(value: str | None) -> str | None:
    """Validate a fixed duration for a data-anchored ``--first`` window."""
    if value is None:
        return None
    try:
        duration = parse_period(value)
    except ValueError as exc:
        raise typer.BadParameter("Use a duration such as 7d, 2w, or 3mo.") from exc
    if value in {"max", "auto", "ytd", "mtd", "wtd", "dtd", "htd"} or duration is None:
        raise typer.BadParameter("Use a duration such as 7d, 2w, or 3mo.")
    return value


def _parse_time_bound(
    value: str, *, now: datetime, tz: str, round_up: bool = False
) -> datetime:
    """Typer wrapper around :func:`termseries.period.parse_time_bound`."""
    try:
        return parse_time_bound(value, now=now, tz=resolve_tz(tz), round_up=round_up)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc


def _resolve_time_range(
    last: str | None,
    first: str | None,
    from_: str | None,
    to: str | None,
    *,
    default_last: str,
    tz: str,
) -> tuple[str, str, tuple[datetime | None, datetime | None] | None, str | None]:
    """Return fetch period, display label, and optional explicit bounds."""
    selected = sum(value is not None for value in (last, first, from_, to))
    if first is not None and selected > 1:
        raise typer.BadParameter(
            "Use --first by itself, not with --last or --from/--to."
        )
    if last is not None and (from_ is not None or to is not None):
        raise typer.BadParameter("Use either --last or --from/--to, not both.")
    if first is not None:
        return "max", f"first {first}", None, first
    if from_ is None and to is None:
        resolved_last = last or default_last
        return resolved_last, resolved_last, None, None
    now = datetime.now(timezone.utc)
    start = _parse_time_bound(from_, now=now, tz=tz) if from_ else None
    # An omitted --to stays None (open-ended, "up to now") rather than being
    # frozen to *now* here -- _run_source's own filtering already treats a
    # None upper bound as "no cap", and the interactive TUI's --from/--to
    # mechanism relies on None meaning "recompute up to now on every fetch"
    # rather than a stale timestamp from whenever the CLI was invoked.
    end = _parse_time_bound(to, now=now, tz=tz, round_up=True) if to else None
    effective_end = end if end is not None else now
    if start is not None and start > effective_end:
        raise typer.BadParameter("--from must not be later than --to.")
    label = f"{from_ or 'start'}..{to or 'now'}"
    # Source APIs accept rolling-period tokens; fetch a range that covers
    # [start, end] and apply the exact bound once, consistently, in
    # _run_source. When the window reaches up to (or past) "now" we know
    # its span, so a day-count duration lets each source pick a properly
    # sized native range -- e.g. Yahoo silently coarsens interval=1d data
    # to monthly/quarterly bars when asked for range=max on a long-lived
    # ticker, even though the actual requested window is narrow. A window
    # anchored to an explicit past --to can't reuse this trick (Yahoo's
    # range parameter always means "ending today"), so it still needs the
    # full "max" history to locate an arbitrary historical window.
    if start is not None and effective_end >= now:
        span_days = max((min(effective_end, now) - start).days + 2, 1)
        fetch_period = f"{span_days}d"
    else:
        fetch_period = "max"
    return fetch_period, label, (start, end), None


def _validate_resample(value: str | None) -> str | None:
    """Validate a positive fixed-width interval for CSV resampling."""
    if value is None:
        return None
    try:
        resample_series([], value)
    except ValueError as exc:
        raise typer.BadParameter(
            f"Use a positive duration such as 1m, 5m, or 1h. {exc}"
        ) from exc
    return value


def _validate_tz(value: str) -> str:
    """Typer callback that validates the --tz option.

    Catches ``ValueError`` (malformed key) and ``LookupError`` (unknown IANA
    zone, e.g. ``ZoneInfoNotFoundError``) so a bad --tz value fails cleanly
    at option-parsing time instead of crashing deep inside rendering.
    """
    try:
        resolve_tz(value)
    except (ValueError, LookupError) as exc:
        raise typer.BadParameter(
            f'{value!r} is not "UTC", "local", or a valid IANA zone name '
            "(e.g. Europe/Berlin)."
        ) from exc
    return value


def _validate_theme(value: str | None) -> str | None:
    """Typer callback that validates the --theme option."""
    if value is not None and value not in _VALID_THEMES:
        raise typer.BadParameter('theme must be "dark", "light", or "auto"')
    return value


def _validate_protocol(value: str | None) -> str | None:
    """Typer callback that validates the --protocol option."""
    if value is not None and value not in _VALID_PROTOCOLS:
        raise typer.BadParameter(
            'protocol must be "auto", "kitty", "iterm2", or "sixel"'
        )
    return value


def _validate_output(value: str | None) -> str | None:
    """Typer callback that validates the --output option.

    Keywords "auto", "inline", and "-" are reserved; any other value is treated
    as a file path and accepted as-is.
    """
    return value


def _validate_gaps(value: str) -> str:
    """Typer callback that validates the --gaps option."""
    if value in ("connect", "show"):
        return value
    try:
        td = parse_period(value)
        if td is None:
            msg = "Invalid gaps value. Use 'connect', 'show', or a duration."
            raise typer.BadParameter(msg)
    except ValueError as exc:
        msg = f"Invalid gaps value {value!r}. Use 'connect', 'show', or a duration."
        raise typer.BadParameter(msg) from exc
    return value


def _validate_cycle(value: str | None) -> str | None:
    """Typer callback that validates the --cycle option in isolation.

    Cross-validation against --mode (--cycle requires --mode seasonal, and
    defaults to "year" when omitted under --mode seasonal) happens in
    ``main()`` once both option values are available.
    """
    if value is None:
        return None
    try:
        parse_cycle(value)
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    return value


def _debug_echo(msg: str) -> None:
    """Print a debug line to stderr when the DEBUG env var is set."""
    import os

    if os.environ.get("DEBUG"):
        typer.echo(f"[debug] {msg}", err=True)


def _version_callback(value: bool) -> None:
    if value:
        from importlib.metadata import version

        typer.echo(f"termseries {version('termseries')}")
        raise typer.Exit()


@app.callback()  # type: ignore[misc]
def main(
    ctx: typer.Context,
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            help="Show version and exit",
            callback=_version_callback,
            is_eager=True,
            rich_help_panel="General",
        ),
    ] = False,
    backend: Annotated[
        Backend,
        typer.Option(help="Rendering backend", rich_help_panel="Backend"),
    ] = Backend.matplotlib,
    port: Annotated[
        int | None,
        typer.Option(min=0, max=65535, help="Local viewer port (default: a free port)"),
    ] = None,
    host: Annotated[
        str | None,
        typer.Option(help="Viewer bind address (default: 127.0.0.1; requires --serve)"),
    ] = None,
    serve: Annotated[
        bool,
        typer.Option(
            help="Serve a local source viewer with editable tickers "
            "(requires --backend plotly)"
        ),
    ] = False,
    controls: Annotated[
        bool,
        typer.Option(help="Include offline chart controls (requires --backend plotly)"),
    ] = False,
    html_fragment: Annotated[
        bool,
        typer.Option(
            "--html-fragment",
            help="Export an HTML fragment (requires --backend plotly)",
            rich_help_panel="Backend",
        ),
    ] = False,
    open_browser: Annotated[
        bool,
        typer.Option(
            "--open",
            help="Open the saved Plotly chart (requires --backend plotly)",
            rich_help_panel="Backend",
        ),
    ] = False,
    ratio: Annotated[
        str | None,
        typer.Option(
            help=(
                'Aspect ratio "W:H", "fit", or "fill" (fill: chart covers the '
                "whole browser viewport; requires --backend plotly) "
                "(default: 4:1; TUI: fit; pixel dimensions infer it when omitted)"
            ),
            rich_help_panel="Chart",
        ),
    ] = None,
    width: Annotated[
        int | None,
        typer.Option(
            min=1,
            help="Output width in pixels (not available with --interactive)",
            rich_help_panel="Chart",
        ),
    ] = None,
    height: Annotated[
        int | None,
        typer.Option(
            min=1,
            help="Output height in pixels (not available with --interactive)",
            rich_help_panel="Chart",
        ),
    ] = None,
    mode: Annotated[
        Mode, typer.Option(help="Chart mode", rich_help_panel="Chart")
    ] = Mode.absolute,
    align: Annotated[
        list[str] | None,
        typer.Option(
            help="Event timestamp: SERIES=ISO_TIMESTAMP (repeat for every series)"
        ),
    ] = None,
    rank_one: Annotated[
        str | None, typer.Option(help="Rank 1 position: top or bottom")
    ] = None,
    rank_ties: Annotated[
        str | None, typer.Option(help="Rank tie connections: dashed or curved")
    ] = None,
    aligned_values: Annotated[
        str | None,
        typer.Option(help="Aligned values: raw or indexed (default indexed)"),
    ] = None,
    ridge_values: Annotated[
        str | None, typer.Option(help="Ridge values: raw, returns, delta")
    ] = None,
    ridge_layout: Annotated[
        str | None, typer.Option(help="Ridge layout: stacked, overlay")
    ] = None,
    cycle: Annotated[
        str | None,
        typer.Option(
            help=(
                'Seasonal cycle length: "year", "quarter", or a duration '
                "(e.g. 90d) -- valid with --mode seasonal or ridge"
            ),
            callback=_validate_cycle,
            rich_help_panel="Chart",
        ),
    ] = None,
    title: Annotated[
        str | None,
        typer.Option(
            help="Custom chart title (default: auto-generated)",
            rich_help_panel="Chart",
        ),
    ] = None,
    legend: Annotated[
        bool,
        typer.Option(
            "--legend/--no-legend",
            help="Show the series legend",
            rich_help_panel="Chart",
        ),
    ] = True,
    colors: Annotated[
        ColorCycle, typer.Option(help="Color cycle", rich_help_panel="Chart")
    ] = ColorCycle.tab10,
    style: Annotated[
        Path | None,
        typer.Option(
            help="Extra .mplstyle file (Matplotlib backend only)",
            rich_help_panel="Chart",
        ),
    ] = None,
    copy: Annotated[
        bool,
        typer.Option(
            "--copy",
            "-c",
            help="Copy chart to clipboard (Matplotlib backend only)",
            rich_help_panel="Output",
        ),
    ] = False,
    interactive: Annotated[
        bool,
        typer.Option(
            "--interactive", "-i", help="Launch TUI", rich_help_panel="Interactive"
        ),
    ] = False,
    reload: Annotated[
        str,
        typer.Option(
            help="Auto-reload: seconds or integer + s/m/h/d (0=off; TUI or --serve)",
            rich_help_panel="Interactive",
        ),
    ] = "0",
    tz: Annotated[
        str,
        typer.Option(
            help='Timezone for x-axis: "UTC", "local", or IANA name',
            callback=_validate_tz,
            rich_help_panel="Chart",
        ),
    ] = "UTC",
    line_style: Annotated[
        LineStyle, typer.Option(help="Line connection style", rich_help_panel="Chart")
    ] = LineStyle.linear,
    gaps: Annotated[
        str,
        typer.Option(
            help='Gap handling: "connect", "show", or duration (e.g. 1h, 30m)',
            callback=_validate_gaps,
            rich_help_panel="Chart",
        ),
    ] = "connect",
    theme: Annotated[
        str | None,
        typer.Option(
            help='Plot theme: "dark", "light", or "auto" (follow terminal, default)',
            callback=_validate_theme,
            rich_help_panel="Chart",
        ),
    ] = None,
    output: Annotated[
        str | None,
        typer.Option(
            help='Output: "auto" (default), "inline", "-" (stdout), or a file path',
            callback=_validate_output,
            rich_help_panel="Output",
        ),
    ] = None,
    protocol: Annotated[
        str | None,
        typer.Option(
            help=(
                'Inline protocol: "auto" (default), "kitty", "iterm2", or '
                '"sixel" (for inline output)'
            ),
            callback=_validate_protocol,
            rich_help_panel="Output",
        ),
    ] = None,
) -> None:
    ctx.ensure_object(dict)
    if interactive and (width is not None or height is not None):
        raise typer.BadParameter("--width/--height cannot be used with --interactive.")
    ctx.obj["backend"] = backend.value
    if port is not None and not serve:
        raise typer.BadParameter("--port requires --serve.")
    if host is not None and not serve:
        raise typer.BadParameter("--host requires --serve.")
    ctx.obj["host"] = host if host is not None else "127.0.0.1"
    ctx.obj["port"] = port or 0
    ctx.obj["serve"] = serve
    controls = controls or serve
    ctx.obj["controls"] = controls
    if controls and (backend != Backend.plotly or html_fragment):
        raise typer.BadParameter(
            "--controls requires --backend plotly and a full HTML document."
        )
    ctx.obj["html_fragment"] = html_fragment
    ctx.obj["open_browser"] = open_browser
    fill = ratio is not None and ratio.strip().lower() == "fill"
    if fill:
        if backend != Backend.plotly:
            raise typer.BadParameter(
                "--ratio fill requires --backend plotly (it is not available "
                "for bitmap output or --interactive)."
            )
        if controls:
            raise typer.BadParameter(
                "--ratio fill cannot be used with --controls or --serve."
            )
        if width is not None or height is not None:
            raise typer.BadParameter(
                "--ratio fill cannot be used with --width/--height."
            )
    ctx.obj["fill"] = fill
    effective_ratio = ("fit" if interactive else "4:1") if ratio is None else ratio
    ctx.obj["ratio"] = (
        None
        if fill or effective_ratio.strip().lower() == "fit"
        else _parse_ratio(effective_ratio)
    )
    ctx.obj["ratio_option"] = ratio.strip().lower() if ratio is not None else None
    ctx.obj["pixel_size"] = _resolve_pixel_size(
        _parse_ratio(ratio)
        if ratio is not None and ratio.strip().lower() not in ("fit", "fill")
        else None,
        width,
        height,
    )
    ctx.obj["mode"] = mode.value
    if rank_ties is not None and (
        mode != Mode.rank or rank_ties not in ("dashed", "curved")
    ):
        raise typer.BadParameter(
            "--rank-ties requires --mode rank and dashed or curved."
        )
    ctx.obj["rank_ties"] = rank_ties or "dashed"
    if rank_one is not None and (
        mode != Mode.rank or rank_one not in ("top", "bottom")
    ):
        raise typer.BadParameter("--rank-one requires --mode rank and top or bottom.")
    ctx.obj["rank_one"] = rank_one or "top"
    if (align or aligned_values is not None) and mode != Mode.aligned:
        raise typer.BadParameter("--align and --aligned-values require --mode aligned.")
    if aligned_values not in (None, "raw", "indexed"):
        raise typer.BadParameter("--aligned-values must be raw or indexed.")
    events = {}
    for entry in align or []:
        name, separator, timestamp = entry.rpartition("=")
        if not separator or not name or name in events:
            raise typer.BadParameter(
                "--align requires unique SERIES=ISO_TIMESTAMP entries."
            )
        try:
            events[name] = parse_time_bound(
                timestamp, now=datetime.now(timezone.utc), tz=resolve_tz(tz)
            )
        except ValueError as exc:
            raise typer.BadParameter(str(exc)) from exc
    ctx.obj["align"] = events
    ctx.obj["aligned_values"] = aligned_values or "indexed"
    if mode in (Mode.seasonal, Mode.ridge) and cycle is None:
        cycle = "year"
    if cycle is not None and mode not in (Mode.seasonal, Mode.ridge):
        raise typer.BadParameter("--cycle is only valid with --mode seasonal or ridge.")
    for option, value, choices in (
        ("ridge-values", ridge_values, ("raw", "returns", "delta")),
        ("ridge-layout", ridge_layout, ("stacked", "overlay")),
    ):
        if value is not None and (mode != Mode.ridge or value not in choices):
            raise typer.BadParameter(
                f"--{option} requires --mode ridge and one of {choices}."
            )
    ctx.obj["ridge_values"] = ridge_values or "raw"
    ctx.obj["ridge_layout"] = ridge_layout or "stacked"
    ctx.obj["cycle"] = cycle
    ctx.obj["title"] = title
    ctx.obj["legend"] = legend
    ctx.obj["colors"] = colors.value
    ctx.obj["style"] = style
    ctx.obj["copy"] = copy
    ctx.obj["interactive"] = interactive
    reload_seconds = _parse_reload(reload)
    if reload_seconds and not (interactive or serve):
        raise typer.BadParameter("--reload requires --interactive or --serve.")
    ctx.obj["reload"] = reload_seconds
    ctx.obj["tz"] = tz
    ctx.obj["line_style"] = line_style.value
    ctx.obj["gaps"] = gaps

    cfg: dict[str, str] | None = None

    if theme is None:
        cfg = _load_config()
        raw = cfg.get("theme", "auto")
        if raw not in _VALID_THEMES:
            typer.echo(
                f"Warning: invalid theme {raw!r} in termseries.env, using 'auto'",
                err=True,
            )
            raw = "auto"
        theme = raw
    ctx.obj["theme"] = theme

    if output is None:
        if cfg is None:
            cfg = _load_config()
        output = cfg.get("output", "auto")
    ctx.obj["output"] = output

    if protocol is None:
        if cfg is None:
            cfg = _load_config()
        raw_protocol = cfg.get("protocol", "auto")
        if raw_protocol not in _VALID_PROTOCOLS:
            typer.echo(
                f"Warning: invalid protocol {raw_protocol!r} in termseries.env,"
                " using 'auto'",
                err=True,
            )
            raw_protocol = "auto"
        protocol = raw_protocol
    ctx.obj["protocol"] = protocol

    if html_fragment and backend != Backend.plotly:
        raise typer.BadParameter("--html-fragment requires --backend plotly.")
    if backend == Backend.plotly:
        if (
            interactive
            or (reload_seconds and not serve)
            or copy
            or style
            or output == "inline"
            or protocol != "auto"
        ):
            raise typer.BadParameter(
                "Plotly does not support --interactive, --reload, --copy, --style, "
                "inline output or terminal protocols; use --protocol auto."
            )
        if output not in ("auto", "-") and Path(output).suffix.lower() not in (
            ".html",
            ".htm",
        ):
            raise typer.BadParameter(
                "Plotly output must use a .html or .htm extension."
            )
        if open_browser and output == "-":
            raise typer.BadParameter("--open requires a file output.")
        from termseries.browser import require_plotly

        try:
            require_plotly()
        except RuntimeError as exc:
            raise typer.BadParameter(str(exc)) from None
    elif open_browser:
        raise typer.BadParameter("--open requires --backend plotly.")

    _debug_echo(f"theme={theme} output={output} protocol={protocol}")
    _debug_echo(f"mode={ctx.obj['mode']} ratio={ctx.obj['ratio']} tz={ctx.obj['tz']}")

    if ctx.invoked_subcommand is None:
        typer.echo(ctx.get_help())
        raise typer.Exit()


@app.command(  # type: ignore[misc]
    epilog=(
        "Examples:\n\n"
        "  termseries yahoo TSLA\n\n"
        "  termseries yahoo TSLA AAPL MSFT --last 1mo\n\n"
        "  termseries --mode indexed yahoo --last 1y TSLA AAPL\n\n"
        "  termseries yahoo TSLA --interval 1d --last max\n"
    )
)
def yahoo(
    ctx: typer.Context,
    tickers: Annotated[
        list[str], typer.Argument(help="Ticker symbols (e.g. TSLA AAPL)")
    ],
    last: Annotated[
        str | None,
        typer.Option(
            "--last",
            "--period",
            help="Rolling window ending now (e.g. 7d, 2w, 3mo, max)",
            callback=_validate_period,
        ),
    ] = None,
    from_: Annotated[
        str | None, typer.Option("--from", help="Inclusive start time")
    ] = None,
    to: Annotated[
        str | None, typer.Option("--to", help="Inclusive end time (default: now)")
    ] = None,
    first: Annotated[
        str | None,
        typer.Option(
            "--first",
            help="Data-anchored duration; can change when history is backfilled",
            callback=_validate_first,
        ),
    ] = None,
    interval: Annotated[
        YahooInterval, typer.Option(help="Chart interval (auto picks by period)")
    ] = YahooInterval.auto,
) -> None:
    """Fetch and plot stock data from Yahoo Finance."""
    period, period_label, time_range, first_period = _resolve_time_range(
        last, first, from_, to, default_last="7d", tz=ctx.obj["tz"]
    )
    if interval.value == "auto":
        resolved = yahoo_auto_interval(period)
    else:
        resolved = interval.value
    interval_label = "Daily" if resolved == "1d" else resolved

    _run_source(
        ctx,
        tickers,
        period,
        partial(fetch_yahoo_series, interval=interval.value, tz=ctx.obj["tz"]),
        cache_resolution=(
            yahoo_auto_interval
            if interval.value == "auto"
            else lambda p: interval.value
        ),
        fetching_message=f"Fetching {', '.join(tickers)} from Yahoo Finance…",
        debug_msg=(
            f"yahoo: period={period} interval={interval.value} resolved={resolved}"
        ),
        interval_label=interval_label,
        time_range=time_range,
        first_period=first_period,
        period_label=period_label,
    )


@app.command(  # type: ignore[misc]
    epilog=(
        "Examples:\n\n"
        "  termseries polymarket will-bitcoin-hit-150k-in-2026\n\n"
        "  termseries polymarket will-bitcoin-hit-150k-in-2026 --outcome no\n\n"
        "  termseries polymarket will-bitcoin-hit-150k-in-2026 --last 30d\n"
    )
)
def polymarket(
    ctx: typer.Context,
    markets: Annotated[
        list[str],
        typer.Argument(
            help="Polymarket market slugs (e.g. will-bitcoin-hit-150k-in-2026)"
        ),
    ],
    last: Annotated[
        str | None,
        typer.Option(
            "--last",
            "--period",
            help="Rolling window ending now (e.g. 7d, 2w, 3mo, max)",
            callback=_validate_period,
        ),
    ] = None,
    from_: Annotated[
        str | None, typer.Option("--from", help="Inclusive start time")
    ] = None,
    to: Annotated[
        str | None, typer.Option("--to", help="Inclusive end time (default: now)")
    ] = None,
    first: Annotated[
        str | None,
        typer.Option(
            "--first",
            help="Data-anchored duration; can change when history is backfilled",
            callback=_validate_first,
        ),
    ] = None,
    outcome: Annotated[
        str,
        typer.Option(
            help='Outcome label to chart, usually "yes" or "no" for binary markets'
        ),
    ] = "yes",
    interval: Annotated[
        PolymarketInterval,
        typer.Option(help="Aggregation interval (auto picks by period)"),
    ] = PolymarketInterval.auto,
    fidelity: Annotated[
        int,
        typer.Option(help="Data fidelity in minutes for the Polymarket history API"),
    ] = 1,
) -> None:
    """Fetch and plot market price data from Polymarket."""
    period, period_label, time_range, first_period = _resolve_time_range(
        last, first, from_, to, default_last="7d", tz=ctx.obj["tz"]
    )
    resolved = (
        polymarket_auto_interval(period) if interval.value == "auto" else interval.value
    )

    _run_source(
        ctx,
        markets,
        period,
        partial(
            fetch_polymarket_series,
            outcome=outcome,
            interval=interval.value,
            fidelity=fidelity,
            tz=ctx.obj["tz"],
        ),
        cache_resolution=(
            polymarket_covering_range
            if interval.value == "auto"
            else lambda p: interval.value
        ),
        fetching_message=f"Fetching {', '.join(markets)} from Polymarket…",
        debug_msg=(
            f"polymarket: period={period} interval={interval.value} resolved={resolved}"
        ),
        interval_label=resolved,
        time_range=time_range,
        first_period=first_period,
        period_label=period_label,
    )


@app.command(  # type: ignore[misc]
    name="csv",
    epilog=(
        "Examples:\n\n"
        "  termseries csv data.csv\n\n"
        "  termseries csv data.csv --last 30d --unit °C\n\n"
        "  termseries csv heart.csv --last 1mo --resample 1m --aggregate mean\n\n"
        "  termseries csv temp.csv humidity.csv --last 7d\n\n"
        "  termseries csv sensors.csv --last 7d  (plots every column)\n\n"
        "  termseries csv sensors.csv:temp,humidity --last 7d\n"
    ),
)
def csv_cmd(
    ctx: typer.Context,
    files: Annotated[
        list[str],
        typer.Argument(
            help=(
                "CSV file paths (timestamp, value). A CSV with a header "
                "row and multiple value columns plots all of them by "
                "default; append :col1,col2 to a path to plot only "
                "specific columns."
            )
        ),
    ],
    last: Annotated[
        str | None,
        typer.Option(
            "--last",
            "--period",
            help="Rolling window ending now (e.g. 7d, 2w, max)",
            callback=_validate_period,
        ),
    ] = None,
    from_: Annotated[
        str | None, typer.Option("--from", help="Inclusive start time")
    ] = None,
    to: Annotated[
        str | None, typer.Option("--to", help="Inclusive end time (default: now)")
    ] = None,
    first: Annotated[
        str | None,
        typer.Option(
            "--first",
            help="Data-anchored duration; can change when history is backfilled",
            callback=_validate_first,
        ),
    ] = None,
    unit: Annotated[str, typer.Option(help="Value unit label")] = "value",
    resample: Annotated[
        str | None,
        typer.Option(
            help="Reduce into fixed UTC buckets (e.g. 1m, 5m, 1h)",
            callback=_validate_resample,
        ),
    ] = None,
    aggregate: Annotated[
        str,
        typer.Option(
            help="Bucket reducer: mean, median, min, max, sum, count, first, last"
        ),
    ] = "mean",
) -> None:
    """Plot time-series data from local CSV files."""
    tz = ctx.obj["tz"]
    period, period_label, time_range, first_period = _resolve_time_range(
        last, first, from_, to, default_last="max", tz=tz
    )

    _run_source(
        ctx,
        files,
        period,
        partial(fetch_csv_series, tz=tz, resample=resample, aggregate=aggregate),
        # Resampling after trimming changes edge buckets; do not reuse across windows.
        cache_resolution=(lambda p: "raw") if resample is None else None,
        fetching_message=f"Reading {', '.join(files)}…",
        value_unit=unit,
        anchor_now=True,
        xlim_fn=lambda data: xlim_now(period, data, tz=resolve_tz(tz)),
        time_range=time_range,
        first_period=first_period,
        period_label=period_label,
    )


@app.command(  # type: ignore[misc]
    epilog=(
        "Examples:\n\n"
        "  termseries hass sensor.temperature\n\n"
        "  termseries hass sensor.temperature sensor.humidity --last 30d\n\n"
        "  termseries --mode absolute hass sensor.power --unit W\n"
    )
)
def hass(
    ctx: typer.Context,
    entities: Annotated[
        list[str], typer.Argument(help="HASS entity IDs (e.g. sensor.temperature)")
    ],
    last: Annotated[
        str | None,
        typer.Option(
            "--last",
            "--period",
            help="Rolling window ending now (e.g. 7d, 2w, max)",
            callback=_validate_period,
        ),
    ] = None,
    from_: Annotated[
        str | None, typer.Option("--from", help="Inclusive start time")
    ] = None,
    to: Annotated[
        str | None, typer.Option("--to", help="Inclusive end time (default: now)")
    ] = None,
    first: Annotated[
        str | None,
        typer.Option(
            "--first",
            help="Data-anchored duration; can change when history is backfilled",
            callback=_validate_first,
        ),
    ] = None,
    unit: Annotated[
        str | None, typer.Option(help="Value unit (auto-detect if omitted)")
    ] = None,
) -> None:
    """Plot sensor data from a Home Assistant instance.

    Requires HASS_SERVER and HASS_TOKEN environment variables.
    """
    try:
        resolved_entities = expand_entities(entities)
        resolved_unit = unit if unit is not None else _detect_unit(resolved_entities[0])
    except (RuntimeError, ValueError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(1) from None

    tz = ctx.obj["tz"]
    period, period_label, time_range, first_period = _resolve_time_range(
        last, first, from_, to, default_last="7d", tz=tz
    )
    _run_source(
        ctx,
        resolved_entities,
        period,
        partial(fetch_hass_series, tz=tz),
        cache_resolution=lambda p: "raw",
        fetching_message=(
            f"Fetching {', '.join(resolved_entities)} from Home Assistant…"
        ),
        value_unit=resolved_unit,
        unit_resolver=_detect_unit if unit is None else None,
        anchor_now=True,
        xlim_fn=lambda data: xlim_now(period, data, tz=resolve_tz(tz)),
        time_range=time_range,
        first_period=first_period,
        period_label=period_label,
    )


@app.command(  # type: ignore[misc]
    name="obsidian",
    epilog=(
        "Examples:\n\n"
        "  termseries obsidian ~/vault/Daily:mood,weight\n\n"
        "  termseries obsidian ~/vault/Daily:mood --last 90d\n\n"
        "  termseries obsidian ~/vault/Daily:weight --unit kg --last 1y\n"
    ),
)
def obsidian(
    ctx: typer.Context,
    dirs: Annotated[
        list[str],
        typer.Argument(
            help=(
                "Obsidian daily-notes directories, each suffixed with "
                ":field1,field2 selecting numeric YAML-frontmatter fields "
                "to plot (mandatory -- fields are never auto-expanded)."
            )
        ),
    ],
    last: Annotated[
        str | None,
        typer.Option(
            "--last",
            "--period",
            help="Rolling window ending now (e.g. 7d, 2w, max)",
            callback=_validate_period,
        ),
    ] = None,
    from_: Annotated[
        str | None, typer.Option("--from", help="Inclusive start time")
    ] = None,
    to: Annotated[
        str | None, typer.Option("--to", help="Inclusive end time (default: now)")
    ] = None,
    first: Annotated[
        str | None,
        typer.Option(
            "--first",
            help="Data-anchored duration; can change when history is backfilled",
            callback=_validate_first,
        ),
    ] = None,
    unit: Annotated[str, typer.Option(help="Value unit label")] = "value",
) -> None:
    """Plot numeric YAML-frontmatter fields from Obsidian daily notes."""
    tz = ctx.obj["tz"]
    period, period_label, time_range, first_period = _resolve_time_range(
        last, first, from_, to, default_last="max", tz=tz
    )
    _run_source(
        ctx,
        dirs,
        period,
        partial(fetch_obsidian_series, tz=tz),
        cache_resolution=lambda p: "raw",
        fetching_message=f"Reading {', '.join(dirs)}…",
        value_unit=unit,
        anchor_now=True,
        xlim_fn=lambda data: xlim_now(period, data, tz=resolve_tz(tz)),
        time_range=time_range,
        first_period=first_period,
        period_label=period_label,
    )


@app.command()  # type: ignore[misc]
def info() -> None:
    """Show terminal environment and inline image protocol support."""
    import os
    import sys

    rows: list[tuple[str, bool | str]] = [
        ("stdout is a TTY", sys.stdout.isatty()),
        ("Kitty protocol", _is_kitty()),
        ("Kitty protocol detect", supports_kitty_graphics()),
        ("iTerm2 protocol", _is_iterm2()),
        ("iTerm2 protocol detect", supports_iterm2_inline_images()),
        ("Sixel protocol", _is_sixel_terminal()),
        ("Sixel protocol detect", supports_sixel()),
        ("SSH session", _is_ssh_session()),
        ("Docker container", _is_docker()),
        ("Terminal pixel width", str(_terminal_pixel_width() or "unknown")),
    ]

    label_w = max(len(label) for label, _ in rows)
    print("Terminal info:")
    for label, value in rows:
        mark = value if isinstance(value, str) else ("yes" if value else "no")
        print(f"  {label:<{label_w}}  {mark}")

    print()
    print("Environment:")
    for var in (
        "TERM",
        "TERM_PROGRAM",
        "LC_TERMINAL",
        "ITERM_SESSION_ID",
        "COLORTERM",
        "COLORFGBG",
        "SSH_CONNECTION",
        "SSH_CLIENT",
    ):
        val = os.environ.get(var)
        if val is not None:
            print(f"  {var}={val}")

    print()
    if not sys.stdout.isatty():
        print("Inline rendering: no (stdout is not a TTY)")
    elif _is_kitty():
        print("Inline rendering: yes (kitty)")
    elif _is_iterm2():
        print("Inline rendering: yes (iterm2)")
    elif _is_sixel_terminal():
        print("Inline rendering: yes (sixel)")
    else:
        print("Inline rendering: no (no supported protocol detected)")


@app.command()  # type: ignore[misc]
def demo() -> None:
    """Run three demo Yahoo Finance plots to showcase different modes."""
    import shlex

    demos = [
        ["yahoo", "TSLA", "AAPL", "MSFT"],
        ["--mode", "indexed", "yahoo", "--period", "1mo", "TSLA", "AAPL", "MSFT"],
        ["--mode", "drawdown", "yahoo", "--period", "1y", "TSLA", "AAPL"],
    ]

    for i, args in enumerate(demos, 1):
        cmd_display = f"termseries {shlex.join(args)}"
        print(f"\n{'=' * 60}")
        print(f"  Demo {i}/{len(demos)}: {cmd_display}")
        print(f"{'=' * 60}\n")
        subprocess.run([sys.executable, "-m", "termseries", *args])
