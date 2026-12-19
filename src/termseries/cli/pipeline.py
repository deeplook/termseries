"""Dispatch a source request to the live viewer, TUI or one-shot renderer."""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from math import gcd
from pathlib import Path
from typing import Any

import typer

from termseries.chart.modes.seasonal import prepare_seasonal
from termseries.chart.preparation import RIGHT_AXIS_MODES, axes_by_unit
from termseries.cli.automation import check_paths, preview, write_metadata
from termseries.cli.config import CliConfig, get_config
from termseries.cli.diagnostics import _debug_echo
from termseries.terminal.geometry import _png_dimensions
from termseries.timeseries.gaps import apply_gaps
from termseries.timeseries.periods import TUI_PERIOD_CHOICES, resolve_tz
from termseries.timeseries.windows import filtered_data
from termseries.types import Backend, DataFormat, Mode, TimeSeries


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
    trading_sessions: dict[str, list[tuple[datetime, datetime]]] | None = None,
    clock_fn: Callable[[dict[str, TimeSeries]], Any] | None = None,
    series_units_fn: Callable[[], dict[str, str]] | None = None,
    statistics: bool = False,
) -> None:
    """Run the shared fetch -> gaps -> render -> output pipeline for a source.

    Every source command (yahoo, polymarket, csv, hass, ...) shares this
    pipeline; only the fetch function and a handful of render/TUI options
    differ between them.
    """
    opts = get_config(ctx)
    display_period = period_label or period

    automation = opts.automation
    if opts.interactive and first_period is not None:
        raise typer.BadParameter(
            "--first cannot be used with --interactive; use --last or "
            "--from/--to instead."
        )
    # Exporting data.csv from data.csv would replace the original, so data output
    # always has its path checked.
    if (
        automation.dry_run
        or automation.metadata is not None
        or opts.data_format is not None
    ):
        source = ctx.info_name or "source"
        try:
            check_paths(opts, source, items)
        except (RuntimeError, OSError, ValueError) as exc:
            raise typer.BadParameter(str(exc)) from exc
        if automation.dry_run:
            preview(opts, source, items, display_period)
            return

    if opts.browser.serve:
        from termseries.cli.live import serve_source
        from termseries.timeseries.cache import ObservationCache

        serve_source(
            opts,
            items,
            period,
            ObservationCache(fetch_fn, cache_resolution),
            source=ctx.info_name or "source",
            display_period=display_period,
            unit_resolver=unit_resolver,
            value_unit=value_unit,
            interval_label=interval_label,
            time_range=time_range,
            first_period=first_period,
        )
        return

    if opts.interactive:
        from termseries.cli import _run_interactive

        interactive_kwargs: dict[str, Any] = {}
        if value_unit is not None:
            interactive_kwargs["value_unit"] = value_unit
        if anchor_now:
            interactive_kwargs["anchor_now"] = True
        if time_range is not None:
            interactive_kwargs["initial_range"] = time_range
            interactive_kwargs["initial_range_label"] = display_period
        if opts.title is not None:
            interactive_kwargs["title"] = opts.title
        if opts.chart.legend_loc != "auto":
            interactive_kwargs["legend_loc"] = opts.chart.legend_loc
        if opts.watch:
            interactive_kwargs.update(
                _watch_settings(
                    ctx.info_name or "source", opts.reload_seconds, statistics
                )
            )
        _run_interactive(
            items,
            period_choices=TUI_PERIOD_CHOICES,
            period=period,
            ratio=opts.size.ratio,
            mode=opts.chart.mode.value,
            baseline=opts.chart.baseline,
            cycle=opts.chart.cycle,
            align=dict(opts.chart.align),
            aligned_values=opts.chart.aligned_values,
            rank_ties=opts.chart.rank_ties,
            rank_one=opts.chart.rank_one,
            ridge_values=opts.chart.ridge_values,
            ridge_layout=opts.chart.ridge_layout,
            legend=opts.legend,
            colors=opts.colors.value,
            fetch_fn=fetch_fn,
            cache_resolution=cache_resolution,
            style_override=opts.style,
            reload_interval=opts.reload_seconds,
            tz=opts.tz,
            line_style=opts.line_style.value,
            theme=opts.theme,
            gaps=opts.gaps,
            **interactive_kwargs,
        )
        raise typer.Exit()

    if debug_msg is not None and not automation.quiet and not automation.json_errors:
        _debug_echo(debug_msg)
    if not automation.quiet and not automation.json_errors:
        typer.echo(fetching_message, err=True)
    try:
        data = fetch_fn(items, period)
        # Trading time measures gaps on its own axis, which needs the clock first.
        trading = trading_sessions is not None or clock_fn is not None
        gaps = "connect" if trading else opts.gaps
        data, limits = filtered_data(data, time_range, first_period, gaps)
        clock = None
        if trading:
            from termseries.timeseries.trading import clock_for_series, common_sessions

            # The axis spans the observations. Requested dates usually start and
            # end at midnight, which would leave blank space around the sessions.
            if clock_fn is not None:
                clock = clock_fn(data)
            else:
                assert trading_sessions is not None
                clock = clock_for_series(data, common_sessions(trading_sessions))
            limits = None
            data = apply_gaps(data, opts.gaps, clock)
        if series_units_fn is not None and opts.data_format is None:
            opts, value_unit = _split_axes_by_unit(
                opts, list(data), series_units_fn, value_unit
            )
        _render_once(
            data,
            opts,
            display_period,
            limits,
            value_unit,
            interval_label,
            xlim_fn,
            labels_fn,
            clock,
        )
    except (RuntimeError, ValueError, OSError) as exc:
        if automation.json_errors:
            raise
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(1) from None


def _watch_settings(source: str, interval: int, statistics: bool) -> dict[str, Any]:
    """How the TUI keeps *source* current, or why it does not."""
    from termseries.tui.watch import watch_policy

    policy = watch_policy(source, interval=interval, statistics=statistics)
    if policy is None:
        # Shown in the app: the TUI would cover a message on stderr at once.
        notice = f"--watch does not follow {source}. Ctrl+R reloads on a timer."
        return {"watch_notice": notice}
    return {"watch": policy}


def _split_axes_by_unit(
    opts: CliConfig,
    names: list[str],
    units_fn: Callable[[], dict[str, str]],
    value_unit: str | None,
) -> tuple[CliConfig, str | None]:
    """Give series in two units a y-axis each, unless the user chose the axes.

    Returns the options and left-axis unit to draw with. Nothing changes when
    ``--right`` or ``--axes single`` was given, for charts that cannot have a
    second axis, or when the series are not in exactly two units.
    """
    chart = opts.chart
    if chart.axes != "auto" or chart.right or opts.interactive or opts.browser.controls:
        return opts, value_unit
    quiet = opts.automation.quiet or opts.automation.json_errors
    try:
        units = units_fn()
    except (RuntimeError, ValueError, OSError) as exc:
        if not quiet:
            typer.echo(f"Note: could not read the units ({exc}).", err=True)
        return opts, value_unit
    split = axes_by_unit(names, units)
    if split is None:
        if len({units[n] for n in names if n in units}) > 2 and not quiet:
            typer.echo(
                "Note: the series have more than two units, so they share one "
                "y-axis; use --right to choose which go on the right.",
                err=True,
            )
        return opts, value_unit
    left, right, right_names = split
    if chart.mode.value not in RIGHT_AXIS_MODES:
        if not quiet:
            typer.echo(
                f"Note: the series are in {left} and {right}, which needs "
                f"--mode {', '.join(RIGHT_AXIS_MODES[:-1])} or "
                f"{RIGHT_AXIS_MODES[-1]} for a y-axis each.",
                err=True,
            )
        return opts, value_unit
    chart = replace(chart, right=right_names, right_unit=right)
    return replace(opts, chart=chart), left


def _render_once(
    data: dict[str, TimeSeries],
    opts: CliConfig,
    display_period: str,
    limits: tuple[datetime, datetime] | None,
    value_unit: str | None,
    interval_label: str | None,
    xlim_fn: Callable[[dict[str, TimeSeries]], Any] | None,
    labels_fn: Callable[[dict[str, TimeSeries]], list[str]] | None,
    trading_clock: Any | None = None,
) -> None:
    notices: list[str] = []
    cycle_count = None
    if opts.chart.mode == Mode.seasonal and not opts.browser.controls:
        wrapped, cycle_count = prepare_seasonal(
            data, opts.chart.cycle or "year", tz=resolve_tz(opts.tz)
        )
        if len(wrapped) == len(data):
            notices.append(
                "Warning: --cycle is as long as or longer than the data "
                "span; only one chunk was produced per series.",
            )
            typer.echo(notices[-1], err=True)
        data = wrapped
    if opts.data_format is not None:
        destination = _export(data, opts, display_period)
        write_metadata(opts, destination, list(data), display_period, None, notices)
        return
    ratio, pixels = _render_size(opts)
    fit_pane = (
        opts.output == "pane"
        and opts.size.ratio is None
        and opts.size.pixel_size is None
    )
    render_kwargs: dict[str, Any] = {
        "mode": opts.chart.mode.value,
        "color_cycle": opts.colors.value,
        "tz": opts.tz,
        "line_style": opts.line_style.value,
        "theme": opts.theme,
        "show_legend": opts.legend,
    }
    if opts.chart.baseline != "start":
        render_kwargs["baseline"] = opts.chart.baseline
    if trading_clock is not None:
        render_kwargs["time_axis"] = "trading"
        render_kwargs["trading_clock"] = trading_clock
    if opts.browser.controls:
        render_kwargs["cycle"] = opts.chart.cycle
    if opts.chart.mode == Mode.rank:
        render_kwargs["rank_ties"] = opts.chart.rank_ties
        render_kwargs["rank_one"] = opts.chart.rank_one
    if opts.chart.mode == Mode.aligned:
        render_kwargs.update(
            align=dict(opts.chart.align), aligned_values=opts.chart.aligned_values
        )
    if opts.chart.mode == Mode.ridge:
        render_kwargs.update(
            cycle=opts.chart.cycle,
            ridge_values=opts.chart.ridge_values,
            ridge_layout=opts.chart.ridge_layout,
        )
    if value_unit is not None:
        render_kwargs["value_unit"] = value_unit
    if opts.chart.right:
        render_kwargs["right"] = opts.chart.right
        if opts.chart.right_unit is not None:
            render_kwargs["right_unit"] = opts.chart.right_unit
    if opts.chart.legend_loc != "auto":
        render_kwargs["legend_loc"] = opts.chart.legend_loc
    if opts.chart.right_legend_loc != "auto":
        render_kwargs["right_legend_loc"] = opts.chart.right_legend_loc
    if interval_label is not None:
        render_kwargs["interval_label"] = interval_label
    if opts.title is not None:
        render_kwargs["title"] = opts.title
    # Wrapped cycles use a synthetic axis, independent of the fetch bounds.
    if opts.chart.mode == Mode.seasonal and not opts.browser.controls:
        render_kwargs["cycle"] = opts.chart.cycle
        render_kwargs["cycle_count"] = cycle_count
        all_ts = [dt for series in data.values() for dt, _ in series]
        if len(all_ts) >= 2:
            render_kwargs["xlim"] = (min(all_ts), max(all_ts))
    elif limits is not None:
        render_kwargs["xlim"] = limits
    elif xlim_fn is not None:
        render_kwargs["xlim"] = xlim_fn(data)
    labels = labels_fn(data) if labels_fn is not None else list(data)
    if opts.backend == Backend.plotly:
        from termseries.browser import output_html, render_html

        if pixels is not None:
            render_kwargs["pixel_size"] = pixels
        html = render_html(
            data,
            ratio,
            display_period,
            fit=opts.size.ratio is None and pixels is None and not opts.size.fill,
            fill=opts.size.fill,
            html_fragment=opts.browser.html_fragment,
            controls=opts.browser.controls,
            **render_kwargs,
        )
        page = None
        if opts.output == "pane":
            destination, page = _html_pane(opts, html, labels, ratio, display_period)
        else:
            destination = output_html(
                html,
                labels,
                ratio,
                display_period,
                output=opts.output,
                open_browser=opts.browser.open_browser,
                quiet=opts.automation.quiet,
            )
        write_metadata(
            opts, destination, list(data), display_period, pixels, notices, page=page
        )
        return
    from termseries.cli import _output_png, _render_png

    pane_chart = None
    if fit_pane and pixels is not None:
        from termseries.terminal.environment import _detect_dark_terminal
        from termseries.terminal.panes.chart import PaneChart

        render_kwargs["theme"] = (
            "dark" if _detect_dark_terminal(opts.theme) else "light"
        )
        pane_chart = PaneChart(data, display_period, render_kwargs.copy(), opts.style)
    if pixels is not None:
        from termseries.render.figure import figure_inches

        render_kwargs["figsize"] = figure_inches(*pixels)
        render_kwargs["save_dpi"] = 100
    png = _render_png(
        data,
        ratio,
        display_period,
        style_override=opts.style,
        **render_kwargs,
    )
    destination = _output_png(
        png,
        labels,
        ratio,
        display_period,
        copy=opts.copy,
        output=opts.output,
        protocol=opts.protocol,
        pane=None if fit_pane and pixels is None else opts.pane,
        pane_chart=pane_chart,
        quiet=opts.automation.quiet,
    )
    if opts.automation.metadata is not None:
        write_metadata(
            opts, destination, list(data), display_period, _png_dimensions(png), notices
        )


def _export(data: dict[str, TimeSeries], opts: CliConfig, period: str) -> str:
    """Write the values of the chart and return where they went."""
    from termseries.chart.export import chart_table, to_csv, to_json

    chart = opts.chart
    table = chart_table(
        data,
        chart.mode.value,
        resolve_tz(opts.tz),
        baseline=chart.baseline,
        cycle=chart.cycle,
        align=chart.align,
        aligned_values=chart.aligned_values,
        ridge_values=chart.ridge_values,
    )
    text = (
        to_csv(table)
        if opts.data_format == DataFormat.csv
        else to_json(table, mode=chart.mode.value, period=period)
    )
    if opts.output != "-":
        Path(opts.output).write_bytes(text.encode("utf-8"))
        if not opts.automation.quiet:
            typer.echo(f"Saved: {opts.output}", err=True)
        return opts.output
    try:
        sys.stdout.buffer.write(text.encode("utf-8"))
        sys.stdout.buffer.flush()
    except BrokenPipeError:
        # A reader such as head has seen enough. Keep Python from flushing again.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    return opts.output


def _html_pane(
    opts: CliConfig,
    html: str,
    labels: list[str],
    ratio: tuple[int, int],
    period: str,
) -> tuple[str, str]:
    """Show the page beside the caller. Returns the output and the page's path."""
    from termseries.output import auto_output_filename
    from termseries.terminal.panes import browser

    path = browser.save_page(
        html, auto_output_filename(labels, period, ratio, extension="html")
    )
    if browser.present(path.as_uri(), opts.pane, opts.automation.quiet):
        return "pane", str(path)
    if not opts.automation.quiet:
        typer.echo(f"Wrote plot to {path}", err=True)
    return str(path), str(path)


def _render_size(
    opts: CliConfig,
) -> tuple[tuple[int, int], tuple[int, int] | None]:
    """Resolve pixel dimensions once, leaving responsive HTML sizing to the browser."""
    ratio: tuple[int, int] = opts.size.ratio or (4, 1)
    pixels: tuple[int, int] | None = opts.size.pixel_size
    if pixels is None and opts.size.ratio is None and opts.backend != Backend.plotly:
        if opts.output == "pane":
            from termseries.terminal.panes.session import pane_size

            try:
                pixels = pane_size(opts.pane)
            except (OSError, RuntimeError) as exc:
                typer.echo(
                    f"Could not measure chart pane: {exc} Saving PNG instead.", err=True
                )
        else:
            from textual_image._terminal import get_cell_size

            size = shutil.get_terminal_size()
            cell = get_cell_size()
            # Leave one row for the shell prompt.
            pixels = (
                max(1, size.columns * cell.width),
                max(1, (size.lines - 1) * cell.height),
            )
    if pixels is not None and opts.size.derive_ratio:
        width, height = pixels
        divisor = gcd(width, height)
        ratio = (width // divisor, height // divisor)
    return ratio, pixels
