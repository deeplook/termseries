"""Global Typer options and cross-option constraints."""

from __future__ import annotations

from contextlib import ExitStack
from pathlib import Path
from typing import Annotated

import typer

from termseries.cli.automation import ErrorFormat
from termseries.cli.config import (
    AutomationOptions,
    BrowserOptions,
    CliConfig,
    _configure_mode,
    _configure_size,
)
from termseries.cli.diagnostics import _debug_echo
from termseries.cli.preferences import Preferences, parse_bool, parse_ratio
from termseries.cli.reports import SOURCES
from termseries.cli.validation import (
    _parse_reload,
    _reload_minimum,
    _validate_cycle,
    _validate_gaps,
    _validate_legend_locations,
    _validate_output,
    _validate_protocol,
    _validate_theme,
    _validate_tz,
)
from termseries.terminal.panes.session import PaneOptions
from termseries.types import (
    Axes,
    Backend,
    ColorCycle,
    DataFormat,
    LegendLoc,
    LineStyle,
    Mode,
)


def _version_callback(value: bool) -> None:
    if value:
        from importlib.metadata import version

        typer.echo(f"termseries {version('termseries')}")
        raise typer.Exit()


def _pane_size(value: str) -> int:
    percent = int(value)
    if not 1 <= percent <= 99:
        raise ValueError("expected 1 to 99")
    return percent


def _pane_host(value: str) -> str:
    if value not in ("auto", "rex", "herdr", "iterm2"):
        raise typer.BadParameter("--pane expects auto, rex, herdr or iterm2.")
    return value


def _split(value: str) -> str:
    if value not in ("below", "right", "above", "left"):
        raise typer.BadParameter("--split expects below, right, above or left.")
    return value


def _data_format(chosen: DataFormat | None, output: str) -> DataFormat | None:
    """Take the data format from ``--format`` or else the output's extension."""
    suffix = "" if output == "-" else Path(output).suffix.lower()
    implied = next((item for item in DataFormat if suffix == f".{item.value}"), None)
    if chosen is None:
        return implied
    if output in ("auto", "inline", "pane"):
        raise typer.BadParameter("--format requires --output - or a file path.")
    if implied not in (None, chosen) or suffix in (".png", ".html", ".htm"):
        raise typer.BadParameter(
            f"--format {chosen.value} does not match the output file {output}."
        )
    return chosen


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
    config: Annotated[
        Path | None,
        typer.Option(
            "--config",
            help="Read preferences from PATH only.",
            rich_help_panel="General",
        ),
    ] = None,
    no_config: Annotated[
        bool,
        typer.Option(
            "--no-config", help="Ignore saved preferences.", rich_help_panel="General"
        ),
    ] = False,
    backend: Annotated[
        Backend,
        typer.Option(help="Rendering backend", rich_help_panel="General"),
    ] = Backend.matplotlib,
    ratio: Annotated[
        str | None,
        typer.Option(
            help=(
                'Aspect ratio "W:H", "fit", or "fill" (fill: chart covers the '
                "whole browser viewport; requires --backend plotly) "
                "(default: 4:1; TUI: fit; pixel dimensions infer it when omitted)"
            ),
            rich_help_panel="Chart size",
        ),
    ] = None,
    width: Annotated[
        int | None,
        typer.Option(
            min=1,
            help="Output width in pixels (not available with --interactive)",
            rich_help_panel="Chart size",
        ),
    ] = None,
    height: Annotated[
        int | None,
        typer.Option(
            min=1,
            help="Output height in pixels (not available with --interactive)",
            rich_help_panel="Chart size",
        ),
    ] = None,
    mode: Annotated[
        Mode, typer.Option(help="Chart mode", rich_help_panel="Chart mode")
    ] = Mode.absolute,
    baseline: Annotated[
        str | None,
        typer.Option(
            rich_help_panel="Mode-specific options",
            help="Indexed reference: start (default), end, or first "
            "finite observation on or after YYYY-MM-DD in --tz",
        ),
    ] = None,
    align: Annotated[
        list[str] | None,
        typer.Option(
            rich_help_panel="Mode-specific options",
            help="Event timestamp: SERIES=ISO_TIMESTAMP (repeat for every series)",
        ),
    ] = None,
    rank_one: Annotated[
        str | None,
        typer.Option(
            rich_help_panel="Mode-specific options",
            help="Rank 1 position: top or bottom",
        ),
    ] = None,
    rank_ties: Annotated[
        str | None,
        typer.Option(
            rich_help_panel="Mode-specific options",
            help="Rank tie connections: dashed or curved",
        ),
    ] = None,
    aligned_values: Annotated[
        str | None,
        typer.Option(
            rich_help_panel="Mode-specific options",
            help="Aligned values: raw or indexed (default indexed)",
        ),
    ] = None,
    ridge_values: Annotated[
        str | None,
        typer.Option(
            rich_help_panel="Mode-specific options",
            help="Ridge values: raw, returns, delta",
        ),
    ] = None,
    ridge_layout: Annotated[
        str | None,
        typer.Option(
            rich_help_panel="Mode-specific options",
            help="Ridge layout: stacked, overlay",
        ),
    ] = None,
    cycle: Annotated[
        str | None,
        typer.Option(
            help=(
                'Seasonal cycle length: "year", "quarter", or a duration '
                "(e.g. 90d) -- valid with --mode seasonal or ridge"
            ),
            callback=_validate_cycle,
            rich_help_panel="Chart mode",
        ),
    ] = None,
    right: Annotated[
        list[str] | None,
        typer.Option(
            help=(
                "Draw SERIES against a second y-axis on the right; repeat for "
                "more (absolute, log, cumulative or delta mode)"
            ),
            rich_help_panel="Chart mode",
        ),
    ] = None,
    right_unit: Annotated[
        str | None,
        typer.Option(
            help="Unit label of the right y-axis (default: the source's unit)",
            rich_help_panel="Chart mode",
        ),
    ] = None,
    axes: Annotated[
        Axes,
        typer.Option(
            help=(
                "auto: series in exactly two units (Home Assistant) get a y-axis "
                "each; single: one axis, as --right sets"
            ),
            rich_help_panel="Chart mode",
        ),
    ] = Axes.auto,
    title: Annotated[
        str | None,
        typer.Option(
            help="Custom chart title (default: auto-generated)",
            rich_help_panel="Appearance",
        ),
    ] = None,
    legend: Annotated[
        bool,
        typer.Option(
            "--legend/--no-legend",
            help="Show the series legend",
            rich_help_panel="Appearance",
        ),
    ] = True,
    legend_loc: Annotated[
        LegendLoc,
        typer.Option(
            help=(
                "Where the legend goes: auto (where it covers least data), below "
                "the plot, or a place inside it"
            ),
            rich_help_panel="Appearance",
        ),
    ] = LegendLoc.auto,
    right_legend_loc: Annotated[
        LegendLoc,
        typer.Option(
            help="Where the legend of the right y-axis goes (requires --right)",
            rich_help_panel="Appearance",
        ),
    ] = LegendLoc.auto,
    colors: Annotated[
        ColorCycle, typer.Option(help="Color cycle", rich_help_panel="Appearance")
    ] = ColorCycle.tab10,
    style: Annotated[
        Path | None,
        typer.Option(
            help="Extra .mplstyle file (Matplotlib backend only)",
            rich_help_panel="Appearance",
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
    serve: Annotated[
        bool,
        typer.Option(
            rich_help_panel="Browser",
            help="Serve a local source viewer with editable tickers "
            "(requires --backend plotly)",
        ),
    ] = False,
    controls: Annotated[
        bool,
        typer.Option(
            rich_help_panel="Browser",
            help="Include offline chart controls (requires --backend plotly)",
        ),
    ] = False,
    html_fragment: Annotated[
        bool,
        typer.Option(
            "--html-fragment",
            help="Export an HTML fragment (requires --backend plotly)",
            rich_help_panel="Browser",
        ),
    ] = False,
    open_browser: Annotated[
        bool,
        typer.Option(
            "--open",
            help="Open the saved Plotly chart (requires --backend plotly)",
            rich_help_panel="Browser",
        ),
    ] = False,
    port: Annotated[
        int | None,
        typer.Option(
            rich_help_panel="Browser",
            min=0,
            max=65535,
            help="Local viewer port (default: a free port)",
        ),
    ] = None,
    host: Annotated[
        str | None,
        typer.Option(
            rich_help_panel="Browser",
            help="Viewer bind address (default: 127.0.0.1; requires --serve)",
        ),
    ] = None,
    interactive: Annotated[
        bool,
        typer.Option(
            "--interactive", "-i", help="Launch TUI", rich_help_panel="Interactive"
        ),
    ] = False,
    reload: Annotated[
        str,
        typer.Option(
            help="Auto-reload: seconds or integer + s/m/h/d (0=off; TUI or --serve; "
            "at least 30s for yahoo and polymarket, maximum 2147483s for --serve)",
            rich_help_panel="Interactive",
        ),
    ] = "0",
    watch: Annotated[
        bool,
        typer.Option(
            "--watch",
            help="Keep the TUI chart current: polls yahoo, polymarket and hass "
            "(--reload sets the interval), redraws csv when a file changes",
            rich_help_panel="Interactive",
        ),
    ] = False,
    tz: Annotated[
        str,
        typer.Option(
            help='Timezone for x-axis: "UTC", "local", or IANA name',
            callback=_validate_tz,
            rich_help_panel="General",
        ),
    ] = "UTC",
    line_style: Annotated[
        LineStyle,
        typer.Option(help="Line connection style", rich_help_panel="Appearance"),
    ] = LineStyle.linear,
    gaps: Annotated[
        str,
        typer.Option(
            help='Gap handling: "connect", "show", or duration (e.g. 1h, 30m)',
            callback=_validate_gaps,
            rich_help_panel="Chart mode",
        ),
    ] = "connect",
    theme: Annotated[
        str | None,
        typer.Option(
            help='Plot theme: "dark", "light", or "auto" (follow terminal, default)',
            callback=_validate_theme,
            rich_help_panel="Appearance",
        ),
    ] = None,
    output: Annotated[
        str | None,
        typer.Option(
            help='Output: "auto" (default), "inline", "pane", "-" (stdout), or PATH '
            "(.csv and .json write the data instead of a chart)",
            callback=_validate_output,
            rich_help_panel="Output",
        ),
    ] = None,
    format_: Annotated[
        DataFormat | None,
        typer.Option(
            "--format",
            help="Write the data instead of a chart, to stdout unless --output "
            "names a file",
            rich_help_panel="Output",
        ),
    ] = None,
    pane: Annotated[
        str | None,
        typer.Option(
            help="Pane host for --output pane or show (auto, rex, herdr, iterm2).",
            rich_help_panel="Output",
        ),
    ] = None,
    split: Annotated[
        str | None,
        typer.Option(
            help="New chart pane direction: below (default), right, above or left.",
            rich_help_panel="Output",
        ),
    ] = None,
    pane_size: Annotated[
        int | None,
        typer.Option(
            min=1,
            max=99,
            help="New pane share in percent (default 50).",
            rich_help_panel="Output",
        ),
    ] = None,
    floating: Annotated[
        bool,
        typer.Option(
            "--floating",
            help="Float a chart in Rex (implies --output pane, defaults to fit).",
            rich_help_panel="Output",
        ),
    ] = False,
    new_pane: Annotated[
        bool | None,
        typer.Option(
            "--new-pane/--reuse-pane",
            help="Open another split or floating chart instead of reusing one.",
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
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run",
            help="Validate a chart request without fetching or rendering.",
            rich_help_panel="Automation",
        ),
    ] = False,
    quiet: Annotated[
        bool,
        typer.Option(
            "--quiet",
            "-q",
            help="Suppress progress and success messages.",
            rich_help_panel="Automation",
        ),
    ] = False,
    metadata: Annotated[
        Path | None,
        typer.Option(
            "--metadata",
            help="Write a JSON report after rendering a chart.",
            rich_help_panel="Automation",
        ),
    ] = None,
    error_format: Annotated[
        ErrorFormat,
        typer.Option(help="Format errors on stderr.", rich_help_panel="Automation"),
    ] = ErrorFormat.text,
) -> None:
    if floating and (split is not None or pane_size is not None):
        raise typer.BadParameter("--split and --pane-size only apply to tiled panes.")
    if floating and output not in (None, "pane"):
        raise typer.BadParameter("--floating requires pane output.")
    explicit_pane = floating or any(
        v is not None for v in (pane, split, pane_size, new_pane)
    )
    if explicit_pane and ctx.invoked_subcommand not in (
        *SOURCES,
        "show",
        "pane",
        "config",
        "demo",
    ):
        raise typer.BadParameter("Pane options require a chart source or show.")
    if format_ is not None:
        if ctx.invoked_subcommand not in SOURCES:
            raise typer.BadParameter("--format requires a data source.")
        if floating:
            raise typer.BadParameter("--format cannot be used with --floating.")
    if ctx.invoked_subcommand == "skills":
        if metadata is not None:
            raise typer.BadParameter("--metadata requires a data source.")
        return

    prefs = Preferences(ctx, config, no_config)
    pane_host = prefs.resolve("pane", _pane_host(pane or "auto"), _pane_host)
    if (floating or ctx.invoked_subcommand == "pane") and pane_host not in (
        "auto",
        "rex",
    ):
        raise typer.BadParameter("Floating charts require Rex. Use --pane rex.")
    if ctx.invoked_subcommand == "pane":
        if (
            floating
            or any(
                v is not None for v in (split, pane_size, new_pane, output, metadata)
            )
            or dry_run
        ):
            raise typer.BadParameter("pane toggle accepts only --pane for placement.")
        ctx.obj = pane_host
        return
    direction = prefs.resolve("split", _split(split or "below"), _split)
    percent = prefs.resolve("pane_size", pane_size or 50, _pane_size)
    fresh = prefs.resolve("new_pane", bool(new_pane), parse_bool)
    transport = None
    if floating:
        prefs.flags.append("--floating")
        if not dry_run and ctx.invoked_subcommand in (*SOURCES, "show"):
            from termseries.terminal.panes import rex_chart

            try:
                rex_chart.origin(pane_host)
            except (OSError, RuntimeError) as exc:
                raise typer.BadParameter(
                    f"Floating charts require a local Rex block. {exc}"
                ) from exc
            resources = ExitStack()
            ctx.call_on_close(resources.close)
            transport = rex_chart.Layer(resources, new=fresh)
    placement = PaneOptions(
        pane_host, direction, percent, new=fresh, floating=floating, transport=transport
    )
    if ctx.invoked_subcommand == "show":
        if (
            dry_run
            or metadata is not None
            or output is not None
            or protocol is not None
            or interactive
            or serve
        ):
            raise typer.BadParameter("show accepts a saved chart and pane options.")
        ctx.obj = placement
        return
    if (dry_run or metadata is not None) and ctx.invoked_subcommand not in SOURCES:
        raise typer.BadParameter("--dry-run and --metadata require a data source.")
    if metadata is not None and (interactive or serve or str(metadata) == "-"):
        raise typer.BadParameter(
            "--metadata requires a file path and a one-shot chart."
        )
    backend = prefs.resolve("backend", backend, Backend)
    if floating and ratio is None and width is None and height is None:
        ratio = "fit"
    ratio = prefs.resolve("ratio", ratio, parse_ratio)
    colors = prefs.resolve("colors", colors, ColorCycle)
    line_style = prefs.resolve("line_style", line_style, LineStyle)
    legend = prefs.resolve("legend", legend, parse_bool)
    tz = prefs.resolve("tz", tz, _validate_tz)
    theme = prefs.resolve("theme", theme or "auto", _validate_theme)
    if floating:
        prefs.saved.pop("output", None)
        output = "pane"
    if format_ is not None and output is None:
        prefs.saved.pop("output", None)
        output = "-"
    output = prefs.resolve("output", output or "auto", str)
    protocol = prefs.resolve("protocol", protocol or "auto", _validate_protocol)

    if explicit_pane and output != "pane" and ctx.invoked_subcommand != "config":
        raise typer.BadParameter("Pane options require --output pane or show.")
    data_format = _data_format(format_, output)
    if data_format is not None and ctx.invoked_subcommand in SOURCES:
        rejected = {
            "--interactive": interactive,
            "--serve": serve,
            "--controls": controls,
            "--html-fragment": html_fragment,
            "--open": open_browser,
            "--copy": copy,
            "--width/--height": width is not None or height is not None,
            "--gaps": gaps != "connect",
        }
        used = [flag for flag, given in rejected.items() if given]
        if used:
            raise typer.BadParameter(
                f"Data output draws no chart, so it does not support {', '.join(used)}."
            )
        # The values are the same for both, and Plotly need not be installed.
        backend = Backend.matplotlib
    html_pane = output == "pane" and backend == Backend.plotly
    if output == "pane" and (interactive or protocol != "auto"):
        raise typer.BadParameter(
            "Pane output does not support --interactive or --protocol."
        )
    if html_pane and (floating or html_fragment or open_browser):
        raise typer.BadParameter(
            "Plotly pane output does not support --floating, --html-fragment or --open."
        )

    if interactive and (width is not None or height is not None):
        raise typer.BadParameter("--width/--height cannot be used with --interactive.")
    if port is not None and not serve:
        raise typer.BadParameter("--port requires --serve.")
    if host is not None and not serve:
        raise typer.BadParameter("--host requires --serve.")
    controls = controls or serve
    if controls and (backend != Backend.plotly or html_fragment):
        raise typer.BadParameter(
            "--controls requires --backend plotly and a full HTML document."
        )
    if (
        html_pane
        and not controls
        and ratio is None
        and width is None
        and height is None
    ):
        ratio = "fill"
    size = _configure_size(ratio, width, height, backend, controls, interactive)
    chart = _configure_mode(
        mode,
        baseline=baseline,
        rank_ties=rank_ties,
        rank_one=rank_one,
        align=align,
        aligned_values=aligned_values,
        cycle=cycle,
        ridge_values=ridge_values,
        ridge_layout=ridge_layout,
        tz=tz,
        right=right,
        right_unit=right_unit,
        legend_loc=legend_loc.value,
        right_legend_loc=right_legend_loc.value,
        axes=axes.value,
    )
    _validate_legend_locations(
        legend_loc.value,
        right_legend_loc.value,
        has_right=bool(chart.right)
        or (axes == Axes.auto and ctx.invoked_subcommand == "hass"),
        legend=legend,
        mode=chart.mode.value,
    )
    if controls and (
        legend_loc != LegendLoc.auto or right_legend_loc != LegendLoc.auto
    ):
        raise typer.BadParameter(
            "--legend-loc requires a one-shot chart or --interactive, not "
            "--controls or --serve."
        )
    if chart.right and (interactive or controls):
        raise typer.BadParameter(
            "--right is only available for one-shot charts, not with "
            "--interactive, --controls or --serve."
        )
    reload_seconds = _parse_reload(reload)
    if reload_seconds and not (interactive or serve):
        raise typer.BadParameter("--reload requires --interactive or --serve.")
    if watch:
        if not interactive:
            raise typer.BadParameter(
                "--watch requires --interactive. For --serve, use --reload."
                if serve
                else "--watch requires --interactive."
            )
        source_given = ctx.get_parameter_source("reload")
        if source_given is not None and source_given.name != "DEFAULT":
            if not reload_seconds:
                raise typer.BadParameter("--watch cannot be used with --reload 0.")
            if ctx.invoked_subcommand == "csv":
                raise typer.BadParameter(
                    "--watch redraws csv when a file changes; omit --reload."
                )
    # Browser timers use signed 32-bit milliseconds.
    if serve and reload_seconds > 2_147_483:
        raise typer.BadParameter("--reload must be at most 2147483s for --serve.")
    minimum = _reload_minimum(ctx.invoked_subcommand)
    if 0 < reload_seconds < minimum:
        raise typer.BadParameter(
            f"--reload must be at least {minimum}s for "
            f"{ctx.invoked_subcommand} (0 turns it off)."
        )

    if html_fragment and backend != Backend.plotly:
        raise typer.BadParameter("--html-fragment requires --backend plotly.")
    if backend == Backend.plotly and ctx.invoked_subcommand not in {
        "config",
        "info",
        "capabilities",
    }:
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
        if output not in ("auto", "-", "pane") and Path(output).suffix.lower() not in (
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
        if html_pane:
            from termseries.terminal.panes import browser

            if not browser.available():
                raise typer.BadParameter(browser.MISSING)
    elif open_browser and backend != Backend.plotly:
        raise typer.BadParameter("--open requires --backend plotly.")

    ctx.obj = CliConfig(
        automation=AutomationOptions(
            dry_run=dry_run,
            quiet=quiet,
            metadata=metadata,
            json_errors=error_format == ErrorFormat.json,
        ),
        preferences=prefs.report(size.ratio, size.pixel_size, size.fill),
        backend=backend,
        size=size,
        chart=chart,
        browser=BrowserOptions(
            serve=serve,
            host=host if host is not None else "127.0.0.1",
            port=port or 0,
            controls=controls,
            html_fragment=html_fragment,
            open_browser=open_browser,
        ),
        title=title,
        legend=legend,
        colors=colors,
        style=style,
        copy=copy,
        interactive=interactive,
        reload_seconds=reload_seconds,
        watch=watch,
        tz=tz,
        line_style=line_style,
        gaps=gaps,
        theme=theme,
        output=output,
        protocol=protocol,
        pane=placement,
        data_format=data_format,
    )
    if not quiet:
        _debug_echo(f"theme={theme} output={output} protocol={protocol}")
        _debug_echo(f"mode={mode.value} ratio={size.ratio} tz={tz}")

    if ctx.invoked_subcommand is None:
        typer.echo(ctx.get_help())
        raise typer.Exit()
